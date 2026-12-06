#!/usr/bin/env python3
# Timestamp: 2026-11-07
# Version: 1.0.0
# Author & Credits: https://www.alawise.es/1-s
"""Sample Mic 1 once and publish a bounded crystallization notebook snapshot."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from email.message import Message
import fcntl
from http.client import HTTPException
import io
import json
import math
import os
from pathlib import Path
import re
import signal
import sqlite3
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import numpy as np
from PIL import Image, PngImagePlugin
from scipy import ndimage


MAX_JPG = 5 * 1024 * 1024
MAX_HIST = 4096
CLV_MST = ("sample_id", "material", "condition_code", "north_deg", "mirrored")
PAT_COD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
TXT_ROI = "Set the camera region before estimating image axes."
TXT_REF = "Set a reference for this sample and camera setup."


def lee_cfg(pth_cfg):
    with pth_cfg.open("rb") as sys_fil:
        dat_buf = sys_fil.read(8193)
    if len(dat_buf) > 8192:
        raise ValueError("Configuration exceeds 8 KiB.")
    cfg_apl = json.loads(dat_buf)
    if not isinstance(cfg_apl, dict):
        raise ValueError("Configuration must be a JSON object.")
    if not isinstance(cfg_apl.get("source"), str):
        raise ValueError("Set source to the Mic 1 MJPEG or JPEG URL.")
    sys_url = urlsplit(cfg_apl["source"])
    if (sys_url.scheme not in ("http", "https") or not sys_url.hostname
            or sys_url.username is not None or sys_url.fragment):
        raise ValueError("Use an HTTP(S) camera URL without user information or a fragment.")
    for txt_clv, cnt_max in (("sample_id", 32), ("material", 32), ("condition_code", 16)):
        txt_val = cfg_apl.get(txt_clv, "")
        if not isinstance(txt_val, str) or len(txt_val) > cnt_max or (
                txt_val and not PAT_COD.fullmatch(txt_val)) or (txt_clv == "material" and not txt_val):
            raise ValueError(f"Invalid {txt_clv} code.")
        cfg_apl[txt_clv] = txt_val
    cnt_fas = cfg_apl.get("phase")
    if cnt_fas is not None and (type(cnt_fas) is not int or not 0 <= cnt_fas <= 3):
        raise ValueError("Phase must be null or an integer from 0 through 3.")
    ang_nrt = cfg_apl.get("north_deg")
    if ang_nrt is not None and (type(ang_nrt) not in (int, float) or not 0 <= ang_nrt < 360):
        raise ValueError("North must be null or an image angle from 0 up to 360 degrees.")
    est_esp = cfg_apl.get("mirrored", False)
    if type(est_esp) is not bool:
        raise ValueError("Mirrored must be a boolean.")
    cfg_apl.update(phase=cnt_fas, north_deg=ang_nrt, mirrored=est_esp)
    dat_roi = cfg_apl.get("roi")
    if dat_roi is not None and (not isinstance(dat_roi, list) or len(dat_roi) != 4
            or any(type(cnt_px) is not int or not 0 <= cnt_px <= 4096 for cnt_px in dat_roi)
            or min(dat_roi[2:]) < 32):
        raise ValueError("ROI must be null or [x, y, width, height] with at least 32 pixels per side.")
    cfg_apl["roi"] = dat_roi
    for txt_clv, val_def, val_min, val_max in (
            ("record_interval_minutes", 15, 1, 1440), ("contrast_min", 22, 1, 255),
            ("min_area_px", 80, 4, 100000), ("min_axis_ratio", 2.2, 1.2, 10),
            ("min_sharpness", 8, 0, 10000)):
        val_cfg = cfg_apl.get(txt_clv, val_def)
        if type(val_cfg) not in (int, float) or not val_min <= val_cfg <= val_max:
            raise ValueError(f"Invalid {txt_clv}. Expected a number in [{val_min}, {val_max}].")
        cfg_apl[txt_clv] = val_cfg
    return cfg_apl


def lee_lin(rsp_env):
    dat_lin = rsp_env.readline(8193)
    if not dat_lin or len(dat_lin) > 8192:
        raise ValueError("Incomplete or oversized multipart header.")
    return dat_lin


def lee_jpg(rsp_env, txt_len, dat_sep=()):
    if txt_len is not None:
        if not re.fullmatch(r"[0-9]{1,8}", txt_len) or not 0 < int(txt_len) <= MAX_JPG:
            raise ValueError("Invalid JPEG length.")
        dat_img = rsp_env.read(int(txt_len))
        if len(dat_img) != int(txt_len):
            raise ValueError("Truncated JPEG.")
        return dat_img

    # With no length, match only MIME delimiter lines and keep the scan bounded.
    pat_sep = re.compile(rb"\r?\n(?:" + b"|".join(map(re.escape, dat_sep))
                         + rb")(?:--)?[ \t]*(?:\r?\n|\Z)") if dat_sep else None
    dat_buf = bytearray()
    while len(dat_buf) <= MAX_JPG:
        cnt_ant = len(dat_buf)
        dat_par = rsp_env.read1(65536)
        dat_buf.extend(dat_par)
        if pat_sep is not None:
            dat_bnd = pat_sep.search(dat_buf, max(0, cnt_ant - 256))
            if dat_bnd and dat_bnd.start() <= MAX_JPG:
                return bytes(dat_buf[:dat_bnd.start()])
        if not dat_par:
            if not dat_sep:
                return bytes(dat_buf)
            break
    raise ValueError("Missing JPEG delimiter or frame exceeds 5 MiB.")


def lee_mjp(rsp_env):
    dat_msg = Message()
    dat_msg["Content-Type"] = rsp_env.headers.get("Content-Type", "")
    txt_typ = dat_msg.get_content_type()
    if txt_typ == "image/jpeg":
        return lee_jpg(rsp_env, rsp_env.headers.get("Content-Length"))
    if txt_typ != "multipart/x-mixed-replace":
        raise ValueError("Mic 1 did not return a JPEG or MJPEG stream.")
    txt_bnd = dat_msg.get_param("boundary")
    if not isinstance(txt_bnd, str) or not re.fullmatch(r"[!-~]{1,72}", txt_bnd):
        raise ValueError("Missing or invalid MJPEG boundary.")
    dat_bnd = txt_bnd.encode("ascii")
    # The Pi relay may include the delimiter's leading hyphens in the parameter.
    dat_sep = (dat_bnd, b"--" + dat_bnd) if dat_bnd.startswith(b"--") else (b"--" + dat_bnd,)
    cnt_pre = 0
    while True:
        dat_lin = lee_lin(rsp_env)
        cnt_pre += len(dat_lin)
        if cnt_pre > 16384:
            raise ValueError("MJPEG part boundary was not found.")
        if dat_lin.rstrip(b"\r\n \t") in dat_sep:
            break
    dat_cab = {}
    cnt_cab = 0
    while True:
        dat_lin = lee_lin(rsp_env)
        cnt_cab += len(dat_lin)
        if cnt_cab > 16384:
            raise ValueError("MJPEG part headers exceed 16 KiB.")
        if dat_lin in (b"\r\n", b"\n"):
            break
        txt_nom, txt_sep, txt_val = dat_lin.decode("ascii").partition(":")
        txt_nom = txt_nom.strip().lower()
        if not txt_sep or not txt_nom or txt_nom in dat_cab:
            raise ValueError("Invalid or repeated MJPEG part header.")
        dat_cab[txt_nom] = txt_val.strip()
    if dat_cab.get("content-type", "").split(";", 1)[0].strip().lower() != "image/jpeg":
        raise ValueError("First MJPEG part is not a JPEG.")
    return lee_jpg(rsp_env, dat_cab.get("content-length"), dat_sep)


class CameraRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Keep the configured endpoint as the only destination for camera traffic.
        return None


def cap_img(url_cam):
    def exp_tmo(sys_sig, sys_frm):
        raise TimeoutError("Camera capture exceeded 20 seconds.")

    sys_ant = signal.signal(signal.SIGALRM, exp_tmo)
    signal.alarm(20)
    try:
        req_cam = Request(url_cam, headers={"Accept": "multipart/x-mixed-replace, image/jpeg",
                                             "User-Agent": "Kamala-Mic1/1.0"})
        with build_opener(CameraRedirect()).open(req_cam, timeout=8) as rsp_env:
            return lee_mjp(rsp_env)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, sys_ant)


def dec_img(dat_img):
    if not dat_img.startswith(b"\xff\xd8") or not dat_img.endswith(b"\xff\xd9"):
        raise ValueError("Camera frame is not a complete JPEG.")
    with Image.open(io.BytesIO(dat_img), formats=["JPEG"]) as obj_img:
        if max(obj_img.size) > 4096 or obj_img.width * obj_img.height > 8_388_608:
            raise ValueError("JPEG dimensions exceed the capture limit.")
        return obj_img.convert("L")


def rec_roi(obj_img, dat_roi):
    pos_x, pos_y, cnt_anc, cnt_alt = dat_roi
    if pos_x + cnt_anc > obj_img.width or pos_y + cnt_alt > obj_img.height:
        raise ValueError("ROI is outside the captured frame.")
    obj_rec = obj_img.crop((pos_x, pos_y, pos_x + cnt_anc, pos_y + cnt_alt))
    obj_rec.thumbnail((768, 768), Image.Resampling.BILINEAR)
    return obj_rec


def med_ejes(obj_ref, obj_rec, dat_roi, cfg_apl):
    dat_pix = np.asarray(obj_rec, dtype=np.float32)
    if float(ndimage.laplace(dat_pix).var()) < cfg_apl["min_sharpness"]:
        return [], "low-detail", "Insufficient image detail for axis estimation."
    dat_dif = dat_pix - np.asarray(obj_ref, dtype=np.float32)
    # Compensate for uniform illumination drift before finding changed regions.
    dat_dif -= np.median(dat_dif)
    dat_msk = np.abs(dat_dif) >= cfg_apl["contrast_min"]
    if float(dat_msk.mean()) > 0.35:
        return [], "field-change", "Large field change. Review the framing and the reference."
    dat_msk = ndimage.binary_opening(dat_msk)
    dat_msk = ndimage.binary_closing(dat_msk)
    dat_lbl, cnt_lbl = ndimage.label(dat_msk, np.ones((3, 3), dtype=bool))
    dat_cnt = np.bincount(dat_lbl.ravel(), minlength=cnt_lbl + 1)
    dat_eje = []
    cnt_anc, cnt_alt = obj_rec.size
    esc_x, esc_y = dat_roi[2] / cnt_anc, dat_roi[3] / cnt_alt
    for idx_lbl, dat_pos in enumerate(ndimage.find_objects(dat_lbl), 1):
        cnt_area = dat_cnt[idx_lbl]
        if not cfg_apl["min_area_px"] <= cnt_area <= dat_lbl.size * 0.15:
            continue
        reg_y, reg_x = dat_pos
        # Edge-touching components are clipped, which can rotate a fitted axis.
        if min(reg_y.start, reg_x.start) <= 1 or reg_y.stop >= cnt_alt - 1 or reg_x.stop >= cnt_anc - 1:
            continue
        dat_y, dat_x = np.nonzero(dat_lbl[dat_pos] == idx_lbl)
        dat_cov = np.cov(dat_x * esc_x, dat_y * esc_y, bias=True)
        val_eig, dat_vec = np.linalg.eigh(dat_cov)
        if val_eig[1] < cfg_apl["min_axis_ratio"] ** 2 * max(val_eig[0], 1e-9):
            continue
        vec_x, vec_y = dat_vec[:, 1]
        ang_deg = round(math.degrees(math.atan2(vec_x, -vec_y)) % 180, 2) % 180
        dat_eje.append((cnt_area, ang_deg))
    dat_eje.sort(reverse=True)
    if not dat_eje:
        return [], "no-axes", "No distinct elongated regions above the configured thresholds."
    return [ang_deg for _, ang_deg in dat_eje[:32]], "estimated", (
        "Estimated image axes of elongated changes against the reference. Review against Mic 1.")


def esc_fil(pth_fil, dat_buf, cnt_mod=0o600):
    pth_tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=pth_fil.parent, prefix=".crystallization-",
                                         delete=False) as sys_fil:
            pth_tmp = Path(sys_fil.name)
            os.fchmod(sys_fil.fileno(), cnt_mod)
            sys_fil.write(dat_buf)
            sys_fil.flush()
            os.fsync(sys_fil.fileno())
        os.replace(pth_tmp, pth_fil)
    finally:
        if pth_tmp is not None:
            pth_tmp.unlink(missing_ok=True)


def fmt_jsn(dat_val):
    return json.dumps(dat_val, separators=(",", ":"), allow_nan=False)


def lee_ref(pth_ref, txt_ref, obj_rec):
    try:
        with Image.open(pth_ref, formats=["PNG"]) as obj_ref:
            if obj_ref.info.get("camera_setup") == txt_ref and obj_ref.size == obj_rec.size:
                return obj_ref.convert("L")
    except FileNotFoundError:
        pass
    return None


def reg_mst(pth_reg, dat_mst, cnt_min):
    if dat_mst is None:
        return []
    with closing(sqlite3.connect(pth_reg)) as sys_db, sys_db:
        sys_db.execute("CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, observation TEXT NOT NULL)")
        dat_fil = sys_db.execute("SELECT observation FROM history ORDER BY id DESC LIMIT 1").fetchone()
        dat_ant = json.loads(dat_fil[0]) if dat_fil else None
        est_reg = dat_ant is None
        if dat_ant is not None:
            cnt_seg = (datetime.fromisoformat(dat_mst["observed_at"])
                       - datetime.fromisoformat(dat_ant["observed_at"])).total_seconds()
            est_cam = any(dat_mst[txt_clv] != dat_ant[txt_clv] for txt_clv in (*CLV_MST, "phase"))
            est_ini = dat_ant["notes"] in (TXT_ROI, TXT_REF) and dat_mst["notes"] not in (TXT_ROI, TXT_REF)
            # Publish a newly calibrated reading immediately, even within the normal record interval.
            est_reg = est_cam or est_ini or cnt_seg >= cnt_min * 60
        if est_reg:
            sys_db.execute("INSERT INTO history (observation) VALUES (?)", (fmt_jsn(dat_mst),))
            sys_db.execute("DELETE FROM history WHERE id <= (SELECT max(id) - ? FROM history)", (MAX_HIST,))
        return [json.loads(txt_jsn) for (txt_jsn,) in sys_db.execute(
            "SELECT observation FROM history ORDER BY id DESC LIMIT 200")]


def run_mic(cfg_apl, pth_sys, pth_tel, est_ref):
    est_mst = bool(cfg_apl["sample_id"]) and cfg_apl["phase"] is not None
    dat_roi = cfg_apl["roi"]
    if est_ref and (not cfg_apl["sample_id"] or dat_roi is None):
        raise ValueError("Set sample_id and roi before capturing a reference.")
    dat_img = cap_img(cfg_apl["source"])
    sys_ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    obj_img = dec_img(dat_img)
    esc_fil(pth_sys / "latest.jpg", dat_img)
    dat_eje = []
    est_cap, txt_not = "waiting-config", ""
    if est_ref or (est_mst and cfg_apl["phase"] > 0 and dat_roi is not None):
        obj_rec = rec_roi(obj_img, dat_roi)
        # Store the setup key with the reference so replacing it is a single atomic operation.
        txt_ref = fmt_jsn([cfg_apl["source"], obj_img.size, dat_roi,
                           cfg_apl["sample_id"], cfg_apl["material"], cfg_apl["condition_code"]])
        pth_ref = pth_sys / "reference.png"
        if est_ref:
            dat_png = io.BytesIO()
            dat_inf = PngImagePlugin.PngInfo()
            dat_inf.add_text("camera_setup", txt_ref)
            obj_rec.save(dat_png, format="PNG", pnginfo=dat_inf)
            esc_fil(pth_ref, dat_png.getvalue())
            print(f"Reference saved at {sys_ts} ({obj_img.width}x{obj_img.height}).")
            return
        obj_ref = lee_ref(pth_ref, txt_ref, obj_rec)
        if obj_ref is None:
            est_cap, txt_not = "waiting-reference", TXT_REF
        else:
            dat_eje, est_cap, txt_not = med_ejes(obj_ref, obj_rec, dat_roi, cfg_apl)
    elif est_mst and cfg_apl["phase"] == 0:
        est_cap, txt_not = "liquid", "Liquid phase entered by the operator."
    elif est_mst:
        est_cap, txt_not = "waiting-roi", TXT_ROI

    dat_mst = None
    if est_mst:
        dat_mst = {txt_clv: cfg_apl[txt_clv] for txt_clv in CLV_MST}
        dat_mst.update(phase=cfg_apl["phase"], observed_at=sys_ts, axes_deg=dat_eje, notes=txt_not)
    dat_obs = reg_mst(pth_sys / "history.sqlite3", dat_mst, cfg_apl["record_interval_minutes"])
    dat_tel = {"version": 1, "updated_at": sys_ts, "capture_status": est_cap,
               "frame_size": list(obj_img.size), "observations": dat_obs}
    dat_buf = (fmt_jsn(dat_tel) + "\n").encode("utf-8")
    if len(dat_buf) > 128 * 1024:
        raise ValueError("Snapshot exceeds 128 KiB.")
    esc_fil(pth_tel, dat_buf, 0o644)
    print(f"{sys_ts}: {obj_img.width}x{obj_img.height}, {est_cap}, {len(dat_eje)} axes.")


def main():
    sys_cfg = argparse.ArgumentParser(description=__doc__)
    sys_cfg.add_argument("--config", type=Path, default=Path("/etc/kamala/crystallization.json"))
    sys_cfg.add_argument("--state-dir", type=Path, default=Path("/var/lib/kamala-crystallization"))
    sys_cfg.add_argument("--output", type=Path,
                         default=Path("/var/www/kamala.pro/html/telemetry-crystallization/state.json"))
    sys_cfg.add_argument("--reference", action="store_true", help="Capture a private baseline and exit.")
    dat_arg = sys_cfg.parse_args()
    os.umask(0o077)
    try:
        cfg_apl = lee_cfg(dat_arg.config)
        with (dat_arg.state_dir / "capture.lock").open("ab") as sys_lck:
            # A manual reference must not race a capture using the previous baseline.
            try:
                fcntl.flock(sys_lck, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as sys_err:
                raise ValueError("Capture already running. Retry after it completes.") from sys_err
            run_mic(cfg_apl, dat_arg.state_dir, dat_arg.output, dat_arg.reference)
    except (OSError, ValueError, HTTPException, sqlite3.Error, Image.DecompressionBombError) as sys_err:
        sys_cfg.exit(1, f"Crystallization: {sys_err}\n")


if __name__ == "__main__":
    main()
