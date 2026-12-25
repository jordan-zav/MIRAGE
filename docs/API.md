# MIRAGE 1.5.0 API

The distribution is mirage-geo, and the import namespace is mirage. A top-level import leaves the engine, GIS, GUI and ONNX runtime unloaded.

## Arrays

~~~text
mirage.extract(
    image, *, route='geomatic', method=None, pixel_size=1.0,
    transform=None, threshold=None, minimum_cells=4, gap_cells=3.0,
    angle=20.0, scales=None, heights=None, model=None, cancelled=None,
    profile='geophysics', normalization=None,
)
~~~

The input is a finite 2D grid of at least 8 × 8 cells. The transform maps pixel corners as (pixel_size, 0, xmin, 0, −pixel_size, ymax). The array caller supplies a north-up metric grid. When transform is omitted, the lower-left corner is (0, 0). Length, pixel size, coordinates, heights and scales are in metres. Link distance is in pixels, and link angle is in degrees. The optional cancelled callback takes no arguments.

mirage.preview accepts the same arguments and runs the same extraction on the supplied array or window. mirage.routes() lists methods and their optional dependencies. mirage.profiles() returns the calibrated configuration and historical profiles.

With no explicit geomatic method, the profile supplies the method and default threshold. For an explicitly named method without a threshold, the default is 0.20 for geomatic methods that trace lines or 0.50 for ONNX. Anisotropy has no effective ridge threshold. For methods using heights or scales, the default heights are 0, 2 and 4 times pixel size and the default scales are 1, 2 and 4 times pixel size.

The result contains lines, matching attributes and a strength array with the input shape. Line attributes include route, method, length, azimuth, strength, scale and height. Unused heights and scales are null. Azimuth is clockwise from north modulo 180 degrees and uses the line's endpoint chord. Worming also returns points as (x, y, continuation height, unscaled gradient amplitude). Anisotropy instead returns a per-cell tangent azimuth array with coherence as strength. See the [profile reference](SCIENTIFIC_PROFILES.md) for scaling.

**result.write(destination, crs, *, raster=None, transform=None)** creates a new GeoPackage with a lineaments layer and, when available, a worms point layer. A requested GeoTIFF requires transform. It contains one strength band, or azimuth and coherence for anisotropy. Anisotropy also writes a valid empty line layer. The CRS labels the supplied coordinates. Existing paths are refused. The io extra supplies standalone I/O.

## Physical-scale recommendations

~~~text
mirage.recommend(
    image, pixel_size_m, *, input_kind='unknown', goal='continuity',
    minimum_length_m=280, smoothing_m=30, linking_gap_m=120,
    simplification_m=4, analysis_pixel_size_m=None,
)
~~~

The function returns a plan with three candidates. Input types are unknown, terrain, magnetic, gravity and optical. Goals are continuity, detail and geometry. analysis_pixel_size_m defaults to the native pixel size. The raster or band-first sample affects the physical-scale plan as described in [parameters](parameters.md).

mirage.adaptive.select_recipe(plan, candidate_id) embeds a candidate choice in a copy of the plan. mirage.adaptive.validate_recipe(recipe, source) checks the schema, selected candidate and source identity and returns the selected candidate. A file recipe requires source identity as returned by mirage.adaptive.source_identity(path).

## File extraction

~~~text
mirage.pipeline.run_extraction_job(
    *, geotiff, out_dir, radi=3, gthr=66, lthr=28, fthr=4, athr=16, dthr=12,
    extraction_mode='signature', geophys_filters=None,
    geophys_extract_type='trough', geophys_stride=1, rgb_conversion='auto',
    workers=1, max_pixels=16000000, profile=None, compute_mode=None,
    cancelled=None, adaptive_recipe=None, geophysics_profile=None,
    geophysics_method=None, geophysics_threshold=None, geophysics_normalization=None,
    fill_gaps=None, max_gap_fraction=None, ignored_options=None, minimum_length_m=None,
)
~~~

The function returns the same summary structure it saves in the JSON report. The output directory must be new or empty. Use extraction_mode='geophysics' and geophysics_profile='geophysics' for calibrated file methods. The default file method is worming, the ridge threshold defaults to 0.50 and normalization defaults to maximum. An optional, positive minimum_length_m filters the final lines from direct calibrated ridge extraction. A selected recipe supplies its own minimum length. When omitted in a direct call, there is no extra physical-length filter. The profile legacy-v120 selects the historical file pipeline. Existing calls with geophys_filters and no explicit profile also select it. Anisotropy reports outputs.anisotropy and returns an empty line layer. The [parameter reference](parameters.md) covers other arguments, units and folder handling.

Calibrated file extraction accepts fill_gaps=True with max_gap_fraction in [0, 1] (default 0.10). The Euclidean distance transform identifies a nearest valid cell for each gap. Lines are clipped to the valid-cell footprint, and the two anisotropy bands restore NoData at those cells. The report records the fill and warns about responses near the gaps.

A selected recipe preserves effective settings. New geophysical plans use mirage-adaptive-2 and record method, threshold, normalization, physical minimum length and any enabled gap filling. Schema mirage-adaptive-1 remains supported and runs its geophysical candidates through legacy-v120. A preview or full run applies the fill limit to the grid it processes.

## Experimental ONNX model

The neural route requires method='onnx' and a manifest dictionary or JSON path. It must contain path, sha256, code_license and weights_license. A relative ONNX path in a JSON manifest is resolved beside that manifest. The supported code licenses are MIT, Apache-2.0 and BSD-3-Clause. The weights field also accepts CC0-1.0.

The bytes are checked against sha256 before ONNX Runtime CPU inference. Optional manifest fields are multiple (8), input_scale (255.0), mean ([103.939, 116.779, 123.68]) and logits (false). Inference rescales the image to [0, 1], pads the right and bottom by reflection, repeats three channels and applies input_scale and channel mean subtraction. The model accepts float32 NCHW; its last output must squeeze to a finite 2D probability map or logits. The returned grid is cropped to the input shape.

**mirage.neural.download_model(url, sha256, destination)** is an explicit HTTPS download with digest verification, a limit of 100,000,000 bytes and a fresh destination. Import and inference do not download weights.

## Provenance

mirage.provenance() reports the installed version, build commit and dirty marker when recorded, direct-install metadata and numerical source hashes. The built QGIS ZIP bundles the same core source. The CLI entry points are mirage and python -m mirage.
