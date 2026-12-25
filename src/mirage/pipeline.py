import json
from datetime import datetime, timezone
from numbers import Real
from pathlib import Path

from ._hashing import sha256_file as _sha256
from ._profiles import resolve_geophysics_options
from .line_core import lineament_extraction_multiband
from .raster_backend import inspect_raster, summarize_vectors
from .version import __version__


def validate_rgb_geotiff(path):
    return inspect_raster(path)


def _summarize_lineaments(shapefile_path):
    return summarize_vectors(shapefile_path)


def _write_markdown_report(report_path, summary):
    md_content = f"""# Reporte de Ejecución - MIRAGE

## Información General
*   **Ráster de Entrada:** {summary["input_raster"]}
*   **Carpeta de Salida:** {summary["output_dir"]}
*   **Archivo Shapefile:** {summary["outputs"]["lineaments"]}
*   **Archivo GeoPackage:** {summary["outputs"]["geopackage"]}
*   **Sistema de Referencia (CRS) de la fuente:** {summary["lineaments"].get("crs", "N/A")}
"""
    effective = summary.get("effective_geophysics")
    if effective:
        # The calibrated profile ignores the numeric legacy controls; listing
        # them as used would misreport how these lineaments were obtained.
        md_content += f"""
## Perfil Geofísico Calibrado
*   **Modo Interpretativo:** {summary["parameters"]["extraction_mode"]}
*   **Perfil:** {summary["geophysics_profile"]}
*   **Método:** {effective["method"]}
*   **Umbral Normalizado:** {effective["threshold"] if effective["threshold"] is not None else "No aplica"}
*   **Normalización:** {effective["normalization"] or "No aplica"}
"""
        minimum = summary['parameters'].get('minimum_length_m')
        if minimum is not None:
            md_content += f"*   **Longitud mínima solicitada (m):** {minimum:g}\n"
        if effective["method"] == "worming":
            md_content += f"""*   **Alturas de Continuación (celdas):** {", ".join(str(value) for value in effective["heights_cells"])}\n"""
        elif effective["method"] == "wavelets":
            md_content += f"""*   **Escalas (celdas):** {", ".join(str(value) for value in effective["scales_cells"])}\n"""
        elif effective["method"] == "anisotropy":
            md_content += f"*   **Ráster de azimut y coherencia:** {summary['outputs']['anisotropy']}\n"
        md_content += """
Los controles numéricos heredados (RADI, GTHR, LTHR, FTHR, ATHR, DTHR, filtros, tipo de estructura, paso de curvatura y conversión RGB) no se aplicaron en este perfil.
"""
    else:
        md_content += f"""
## Parámetros Utilizados
*   **Modo Interpretativo:** {summary["parameters"]["extraction_mode"]}
*   **Radio de Suavizado (RADI):** {summary["parameters"]["radi"]}
*   **Umbral de Borde Canny (GTHR):** {summary["parameters"]["gthr"]}
*   **Longitud Mínima en Píxeles (LTHR):** {summary["parameters"]["lthr"]}
*   **Tolerancia de Simplificación (FTHR):** {summary["parameters"]["fthr"]}
*   **Diferencia Angular Máxima (ATHR):** {summary["parameters"]["athr"]}°
*   **Distancia de Enlace Máxima (DTHR):** {summary["parameters"]["dthr"]} px
"""
        if summary["parameters"]["extraction_mode"] == "geophysics":
            md_content += f"""*   **Filtros Geofísicos:** {summary["parameters"].get("geophys_filters", "")}
*   **Tipo de Estructura:** {summary["parameters"].get("geophys_extract_type", "")}
*   **Paso de Curvatura (Stride):** {summary["parameters"].get("geophys_stride", 1)}
"""

        if "rgb_conversion" in summary["parameters"]:
            md_content += f"""*   **Método de Conversión RGB:** {summary["parameters"]["rgb_conversion"]}\n"""

    gaps = summary.get('gap_fill')
    if gaps is not None:
        md_content += f"""
## Relleno de huecos
*   **Celdas rellenadas:** {gaps['filled_cells']} ({gaps['filled_fraction']:.2%} del total)
*   **Fracción máxima:** {gaps['max_gap_fraction']:.2%}

{gaps['warning']}
"""

    md_content += f"""
## Resumen de Lineamientos
*   **Cantidad Detectada:** {summary["lineaments"]["count"]}
*   **Unidades de Medida:** {summary["lineaments"]["units"]}
*   **Longitud Total:** {summary["lineaments"]["total_length"]:.2f}
*   **Longitud Promedio:** {summary["lineaments"]["mean_length"]:.2f}
*   **Longitud Máxima:** {summary["lineaments"]["max_length"]:.2f}
*   **Longitud Mínima:** {summary["lineaments"]["min_length"]:.2f}

> [!NOTE]
> **Control de CRS y Datum en Arqueología y Geofísica:**
> La precisión espacial centimétrica/métrica es crítica para correlacionar lineamientos con excavaciones y muros. Asegúrate de que el CRS del ráster de entrada coincida con el CRS maestro del proyecto. Si trabajas en Perú y utilizas cartografía antigua en PSAD56, realiza la transformación al marco moderno (WGS84 / SIRGAS UTM) para evitar desfases de posicionamiento.
"""
    report_path.write_text(md_content, encoding="utf-8")


def run_extraction_job(
    *, geotiff, out_dir, radi=3, gthr=66, lthr=28, fthr=4, athr=16, dthr=12,
    extraction_mode="signature", geophys_filters=None,
    geophys_extract_type="trough", geophys_stride=1, rgb_conversion="auto",
    workers=1, max_pixels=16_000_000, profile=None, compute_mode=None,
    cancelled=None, adaptive_recipe=None, geophysics_profile=None,
    geophysics_method=None, geophysics_threshold=None, geophysics_normalization=None,
    fill_gaps=None, max_gap_fraction=None, ignored_options=None, minimum_length_m=None,
):
    """Extract a raster to a new or empty folder and return the run report.

    Direct calibrated line methods accept a positive minimum_length_m after
    masking. A selected adaptive recipe supplies its own minimum length.
    """
    geophysics_options = (geophysics_method, geophysics_threshold, geophysics_normalization)
    if adaptive_recipe is not None:
        from .adaptive import CALIBRATED_SCHEMA, validate_recipe

        if minimum_length_m is not None:
            raise ValueError('Set minimum length in the recipe when using a selected recipe.')
        candidate = validate_recipe(adaptive_recipe, geotiff)
        minimum_length_m = adaptive_recipe['requested_scale_m']['minimum_length']
        mismatch = 'Recipe differs from execution parameters. Preview/select again.'
        if candidate['mode'] != extraction_mode:
            raise ValueError(mismatch)
        if adaptive_recipe['schema'] == CALIBRATED_SCHEMA:
            planned = (candidate['method'], candidate['threshold'], candidate['normalization'])
            if (geophysics_profile not in (None, 'geophysics')
                    or any(value is not None and value != expected
                           for value, expected in zip(geophysics_options, planned))):
                raise ValueError(mismatch)
            geophysics_profile = 'geophysics'
            geophysics_options = planned
            gaps = adaptive_recipe.get('gap_fill')
            if gaps:
                if fill_gaps is False or max_gap_fraction not in (None, gaps['max_gap_fraction']):
                    raise ValueError(mismatch)
                fill_gaps = True
                max_gap_fraction = gaps['max_gap_fraction']
        else:
            actual = dict(RADI=radi, GTHR=gthr, LTHR=lthr, FTHR=fthr, ATHR=athr, DTHR=dthr)
            if candidate['params'] != actual:
                raise ValueError(mismatch)
            if extraction_mode == 'geophysics':
                if (geophysics_profile not in (None, 'legacy-v120') or geophys_filters != candidate['filter']
                        or geophys_extract_type != candidate['feature']):
                    raise ValueError(mismatch)
                geophysics_profile = 'legacy-v120'
    metadata = inspect_raster(geotiff, max_pixels=max_pixels)
    scientific_profile = geophysics_profile or ('legacy-v120' if adaptive_recipe or geophys_filters is not None else 'geophysics')
    if scientific_profile not in ('geophysics', 'legacy-v120'):
        raise ValueError('File geophysics profile must be geophysics or legacy-v120.')
    calibrated = extraction_mode == 'geophysics' and scientific_profile == 'geophysics'
    if not calibrated and any(value is not None for value in geophysics_options):
        raise ValueError('Geophysics method, threshold and normalization require the calibrated geophysics mode.')
    effective = resolve_geophysics_options(*geophysics_options) if calibrated else None
    if adaptive_recipe is None and minimum_length_m is not None:
        if not calibrated or effective['method'] == 'anisotropy':
            raise ValueError('Minimum length in metres requires calibrated geophysics line extraction.')
        if (not isinstance(minimum_length_m, Real) or isinstance(minimum_length_m, bool)
                or not 0 < minimum_length_m < float('inf')):
            raise ValueError('Minimum length in metres must be finite and positive.')
        minimum_length_m = float(minimum_length_m)
    if not calibrated and (fill_gaps or max_gap_fraction is not None):
        raise ValueError('Gap filling requires the calibrated geophysics mode.')
    max_gap_fraction = .10 if max_gap_fraction is None else max_gap_fraction
    if not isinstance(max_gap_fraction, (int, float)) or not 0 <= max_gap_fraction <= 1:
        raise ValueError('max_gap_fraction must be in [0, 1].')
    output = Path(out_dir)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise FileExistsError("Choose a new or empty output folder; previous results are never overwritten.")
    reservation = output/'mirage_run.json'
    state = {"status": "running", "version": __version__,
             "started_utc": datetime.now(timezone.utc).isoformat()}
    # Exclusive creation also protects two tasks that observed an empty folder.
    with reservation.open('x', encoding='utf-8') as handle:
        json.dump(state, handle)
    try:
        out_base = output/'lineaments'
        if calibrated:
            from ._raster_extraction import extract_file
            outputs, gaps = extract_file(geotiff, out_base, options=effective, cancelled=cancelled,
                fill_gaps=fill_gaps, max_gap_fraction=max_gap_fraction,
                minimum_length_m=minimum_length_m)
        else:
            shapefile_path = lineament_extraction_multiband(
                geotiff=geotiff, out_base=str(out_base), radi=radi, gthr=gthr,
                lthr=lthr, fthr=fthr, athr=athr, dthr=dthr,
                extraction_mode=extraction_mode, geophys_filters=geophys_filters,
                geophys_extract_type=geophys_extract_type, geophys_stride=geophys_stride,
                rgb_conversion=rgb_conversion, workers=workers, max_pixels=max_pixels,
                cancelled=cancelled, minimum_length_m=minimum_length_m,
            )
            outputs = {"lineaments": shapefile_path, "geopackage": str(out_base.with_suffix('.gpkg'))}
        report_path = output/'mirage_report.json'
        markdown_path = output/'mirage_report.md'
        summary = {
            "version": __version__, "input_raster": str(Path(geotiff)),
            "input_sha256": _sha256(geotiff), "raster": metadata,
            "adaptive_recipe": adaptive_recipe,
            "geophysics_profile": scientific_profile if extraction_mode == 'geophysics' else None,
            "output_dir": str(output), "profile": profile, "compute_mode": compute_mode,
            "outputs": {**outputs,
                        "report": str(report_path), "report_markdown": str(markdown_path)},
            "parameters": {"radi": int(radi), "gthr": int(gthr), "lthr": int(lthr),
                           "fthr": float(fthr), "athr": float(athr), "dthr": float(dthr),
                           "extraction_mode": extraction_mode, "geophys_filters": geophys_filters,
                           "geophys_extract_type": geophys_extract_type,
                           "geophys_stride": int(geophys_stride), "rgb_conversion": rgb_conversion,
                           "workers": workers, "max_pixels": max_pixels,
                           "fthr_units": "source CRS map units"},
            "lineaments": _summarize_lineaments(outputs["lineaments"]),
        }
        if extraction_mode == 'geophysics':
            summary['legacy_controls_applied'] = scientific_profile == 'legacy-v120'
            if calibrated:
                if effective['method'] == 'anisotropy':
                    effective = dict(effective, threshold=None, normalization=None)
                if (effective['method'], effective['threshold'], effective['normalization']) != ('worming', 0.5, 'maximum'):
                    for key in ('validation_f1', 'bank_manifest_sha256', 'protocol'):
                        effective.pop(key, None)
                summary['effective_geophysics'] = effective
                if minimum_length_m is not None:
                    summary['parameters']['minimum_length_m'] = minimum_length_m
                if fill_gaps:
                    summary['gap_fill'] = dict(gaps, max_gap_fraction=max_gap_fraction,
                        method='nearest', warning='El relleno puede crear bordes junto al hueco.')
        if ignored_options is not None:
            summary['ignored_options'] = list(ignored_options)
        report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        _write_markdown_report(markdown_path, summary)
        state.update(status='complete', finished_utc=datetime.now(timezone.utc).isoformat(),
                     input_sha256=summary['input_sha256'], outputs=summary['outputs'])
        reservation.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
        return summary
    except Exception as error:
        state.update(status='cancelled' if isinstance(error, InterruptedError) else 'failed',
                     finished_utc=datetime.now(timezone.utc).isoformat(), error=str(error))
        reservation.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
        raise
