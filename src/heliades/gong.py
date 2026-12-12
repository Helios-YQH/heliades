"""Metadata and pixel integrity checks for NSO GONG H-alpha science frames."""

from datetime import datetime

from .data import load_manifest, metadata_value, resolve_asset, sha256

ARCHIVE = "https://nso.edu/data/nisp-data/h-alpha/"


def inspect_gong(manifest_path):
    from astropy.io import fits

    manifest = load_manifest(manifest_path)
    frames = []
    for asset in manifest["assets"]:
        if asset["kind"] != "science_fits":
            raise ValueError("GONG inspection requires science_fits assets")
        path = resolve_asset(manifest_path, asset["path"])
        with fits.open(path) as hdus:
            hdus.verify("exception")
            image_hdu = next(
                (hdu for hdu in hdus if isinstance(hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU))
                 and len(hdu.shape) == 2),
                None,
            )
            if image_hdu is None:
                raise ValueError(f"{path.name}: missing two-dimensional image")
            header = image_hdu.header
            if header.get("TELESCOP") != "NSO-GONG" or header.get("IMTYPE", "").strip() != "H-ALPHA":
                raise ValueError(f"{path.name}: expected NSO-GONG H-alpha observation")
            # Reading the pixels also exercises the fpack compression path.
            pixels = image_hdu.data
            frames.append({
                "path": asset["path"], "sha256": asset["sha256"], "source": asset["source"],
                "site": header["SITE"], "channel": "H-alpha",
                "wavelength_angstrom": metadata_value(header.get("WAVELNTH")),
                "time": {"start_utc": header["DATE-OBS"], "fits_key": "DATE-OBS",
                         "exposure_seconds": metadata_value(header.get("EXPTIME"))},
                "units": metadata_value(header.get("BUNIT")),
                "shape": list(pixels.shape), "pixel_min": int(pixels.min()), "pixel_max": int(pixels.max()),
                "wcs": {key: metadata_value(header.get(key)) for key in
                        ("WCSNAME", "CTYPE1", "CTYPE2", "CRPIX1", "CRPIX2", "SOLAR-R")},
                "calibration": {key: metadata_value(header.get(key)) for key in ("BC-METHD", "BC-SCALE")},
                "quality_header": {key: metadata_value(header.get(key)) for key in ("SHARPNSS", "SKYBRITE")},
                "split": asset["split"], "group_id": metadata_value(None, "no region/event assigned"),
            })

    if len({frame["site"] for frame in frames}) != 1:
        raise ValueError("inspect one GONG site per sequence")
    frames.sort(key=lambda frame: frame["time"]["start_utc"])
    times = [datetime.fromisoformat(frame["time"]["start_utc"]) for frame in frames]
    intervals = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    if any(seconds <= 0 for seconds in intervals):
        raise ValueError("duplicate or out-of-order observation timestamps")
    return {"dataset_id": manifest["dataset_id"], "manifest_sha256": sha256(manifest_path),
            "archive": ARCHIVE, "frames": frames, "intervals_seconds": intervals}
