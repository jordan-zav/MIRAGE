import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np

from ._profiles import GEOPHYSICS_METHODS, NORMALIZATIONS
from .adaptive import recipe_job_options, validate_recipe
from .ai.parameter_advisor import recommend_settings
from .config import FEATURE_MODES, PRESETS
from .pipeline import run_extraction_job, validate_rgb_geotiff

AUTO_READ_MAX_DIM = 1400
LEGACY_OVERRIDES = ("radi", "gthr", "lthr", "fthr", "athr", "dthr", "gp_type", "gp_stride")


def _build_parser():
    parser = argparse.ArgumentParser(description="MIRAGE geospatial signature extraction")
    parser.add_argument("-i", "--input", required=True, nargs="+", help="Input GeoTIFF(s)")
    parser.add_argument("-o", "--output", required=True, help="Output directory")
    parser.add_argument(
        "--profile",
        choices=list(PRESETS.keys()),
        default="Structural continuity",
        help="Starting parameter profile",
    )
    parser.add_argument(
        "--feature-mode",
        choices=list(FEATURE_MODES.keys()),
        default="Geological signature",
        help="Interpretation goal",
    )
    parser.add_argument("--radi", type=int)
    parser.add_argument("--gthr", type=int)
    parser.add_argument("--lthr", type=int)
    parser.add_argument("--fthr", type=float)
    parser.add_argument("--athr", type=float)
    parser.add_argument("--dthr", type=float)
    parser.add_argument(
        "--compute",
        choices=("auto", "cpu", "gpu"),
        default="auto",
        help="Compute backend preference for auto-recommendation (GUI remains unchanged).",
    )
    parser.add_argument("--recipe", type=Path, help="Selected adaptive recipe JSON; source identity is checked")
    parser.add_argument("--input-kind", choices=("unknown", "terrain", "magnetic", "gravity", "optical"), default="unknown")
    parser.add_argument("--auto", action="store_true", help="Analyze the raster and recommend settings")
    parser.add_argument('--geophysics-profile', choices=('geophysics', 'legacy-v120'),
                        help='Calibrated geophysics default, or unchanged v1.2 file processing; saved recipes select their profile')
    parser.add_argument('--gp-method', choices=GEOPHYSICS_METHODS, help='Calibrated method (default: worming)')
    parser.add_argument('--gp-threshold', type=float, help='Normalized geophysical threshold in [0, 1] (default: 0.50)')
    parser.add_argument('--gp-normalization', choices=NORMALIZATIONS,
                        help='Response normalization (default: historical min-max, maximum)')
    parser.add_argument('--fill-gaps', action='store_true',
                        help='Fill bounded NoData gaps in calibrated geophysics')
    parser.add_argument('--max-gap-fraction', type=float,
                        help='Maximum fraction of cells to fill in [0, 1] (default: 0.10)')
    parser.add_argument(
        "--gp-filters",
        default=None,
        help="Comma-separated geophysics filters list (TDR, AS, VDR1, VDR2, THDR, none)",
    )
    parser.add_argument(
        "--gp-type",
        choices=("trough", "ridge"),
        help="Type of structure to extract: trough (lows) or ridge (highs)",
    )
    parser.add_argument(
        "--gp-stride",
        type=int,
        help="Grid stride / scale for local quadratic curvature analysis (1=3x3, 2=5x5, etc.)",
    )
    parser.add_argument(
        "--rgb-conversion",
        choices=("auto", "average", "gli", "vari", "luma"),
        default="auto",
        help="RGB-to-grayscale conversion method for multiband images (auto, average, gli, vari, luma)",
    )
    return parser


def _preset_parameters(profile_name):
    preset = PRESETS[profile_name]
    return {key: preset[key] for key in ("RADI", "GTHR", "LTHR", "FTHR", "ATHR", "DTHR")}


def _read_analysis_sample(src, out_h, out_w):
    from rasterio.enums import Resampling
    if src.count == 1:
        return src.read(
            1,
            out_shape=(out_h, out_w),
            resampling=Resampling.bilinear,
        ).astype(np.float32)

    return src.read(
        indexes=[1, 2, 3],
        out_shape=(3, out_h, out_w),
        resampling=Resampling.bilinear,
    ).astype(np.float32)


def _resolve_parameters(args, infile):
    validate_rgb_geotiff(infile)
    params = _preset_parameters(args.profile)
    if args.auto:
        # Only the automatic recommendation resamples through Rasterio; the
        # extraction itself also runs on host GDAL, without the io extra.
        try:
            import rasterio
            from rasterio.enums import ColorInterp
        except ImportError as exc:
            raise SystemExit('--auto requires Rasterio: pip install "mirage-geo[io]"') from exc
        with rasterio.open(infile) as src:
            h, w = src.height, src.width
            scale = min(1.0, AUTO_READ_MAX_DIM / float(max(h, w)))
            out_h = max(64, int(round(h * scale)))
            out_w = max(64, int(round(w * scale)))
            interps = tuple(src.colorinterp or ())
            source_hint = {
                "input_kind": args.input_kind,
                "goal": "geometry" if args.feature_mode == "Archaeological signature" else "continuity",
                "is_true_color_rgb": (
                    len(interps) >= 3
                    and interps[0] == ColorInterp.red
                    and interps[1] == ColorInterp.green
                    and interps[2] == ColorInterp.blue
                )
            }
            data = _read_analysis_sample(src, out_h, out_w)
            pixel_size = abs(src.transform.a) * (h / float(out_h))
        recommendation = recommend_settings(data, pixel_size, compute_mode=args.compute, source_hint=source_hint)
        params = recommendation["params"]
        feature_mode = recommendation["feature_mode"]
        profile = recommendation["profile"]
    else:
        feature_mode = args.feature_mode
        profile = args.profile

    overrides = {
        "RADI": args.radi,
        "GTHR": args.gthr,
        "LTHR": args.lthr,
        "FTHR": args.fthr,
        "ATHR": args.athr,
        "DTHR": args.dthr,
    }
    for key, value in overrides.items():
        if value is not None:
            params[key] = value

    return params, feature_mode, profile


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.recipe and args.auto:
        parser.error("A selected recipe cannot be combined with --auto.")

    # Expand any glob patterns in input files
    infiles = []
    for pattern in args.input:
        matched = glob.glob(pattern)
        if matched:
            infiles.extend(matched)
        else:
            infiles.append(pattern)

    if not infiles:
        print("mirage: error: No input files found.", file=sys.stderr)
        return 1

    use_subdirs = len(infiles) > 1
    summaries = []

    for infile in infiles:
        recipe = json.loads(args.recipe.read_text(encoding='utf-8')) if args.recipe else None
        if recipe:
            candidate = validate_recipe(recipe, infile)
            options = recipe_job_options(recipe, candidate)
            profile = 'Adaptive '+recipe['selected']
            if (args.geophysics_profile and options.get('geophysics_profile')
                    and args.geophysics_profile != options['geophysics_profile']):
                parser.error('A selected recipe cannot be combined with a different geophysics profile.')
        else:
            params, feature_mode, profile = _resolve_parameters(args, infile)
            resolved_mode_val = FEATURE_MODES[feature_mode]['value']
            options = {k.lower(): v for k, v in params.items()}
            options.update(extraction_mode=resolved_mode_val, geophysics_profile=args.geophysics_profile)
            if resolved_mode_val == 'geophysics':
                options.update(geophys_filters=args.gp_filters or ('TDR,AS' if args.geophysics_profile == 'legacy-v120' else None),
                               geophys_extract_type=args.gp_type or 'trough',
                               geophys_stride=1 if args.gp_stride is None else args.gp_stride)

        calibrated = options['extraction_mode'] == 'geophysics' and (
            options.get('geophysics_profile') == 'geophysics'
            or (options.get('geophysics_profile') is None and options.get('geophys_filters') is None))
        explicit_legacy = ['--' + name.replace('_', '-') for name in LEGACY_OVERRIDES
                           if getattr(args, name) is not None]
        if recipe and not calibrated and any(getattr(args, name) is not None for name in LEGACY_OVERRIDES[:6]):
            parser.error("A selected recipe cannot be combined with legacy numeric parameter overrides.")
        ignored = explicit_legacy if calibrated else []
        if ignored:
            print('mirage: warning: calibrated geophysics ignores ' + ', '.join(ignored), file=sys.stderr)
        for key, value in (
            ('geophysics_method', args.gp_method), ('geophysics_threshold', args.gp_threshold),
            ('geophysics_normalization', args.gp_normalization), ('max_gap_fraction', args.max_gap_fraction),
        ):
            if value is not None:
                options[key] = value
        if args.fill_gaps:
            options['fill_gaps'] = True

        if use_subdirs:
            out_dir = Path(args.output) / Path(infile).stem
        else:
            out_dir = Path(args.output)

        summary = run_extraction_job(
            geotiff=infile,
            out_dir=str(out_dir),
            rgb_conversion=args.rgb_conversion,
            adaptive_recipe=recipe,
            profile=profile,
            compute_mode=args.compute,
            ignored_options=ignored,
            **options,
        )
        summary["profile"] = profile
        summary["compute_mode"] = args.compute
        summaries.append(summary)

    if use_subdirs:
        print(json.dumps(summaries, indent=2, ensure_ascii=False))
    else:
        print(json.dumps(summaries[0], indent=2, ensure_ascii=False))
    return 0


def console(argv=None):
    """Console entry point: expected failures end with one line, not a traceback.

    main() keeps raising, so callers that drive the CLI in process can still
    handle the original exception.
    """
    try:
        return main(argv)
    except (ValueError, OSError, ImportError, RuntimeError) as error:
        print(f"mirage: error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(console())
