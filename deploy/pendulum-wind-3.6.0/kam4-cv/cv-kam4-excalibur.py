#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-12-01
# Version: 4.4.0-excalibur
# Author and Credits: https://www.alawise.es/1-s

import os
import sys
import math
import time
import threading
import collections
import urllib.request
import numpy as np
import cv2
from urllib.parse import urlparse, parse_qs
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# --- System Layer Variables (Latin / Greek / Andorran abbreviated) ---
src_url = sys.argv[1] if len(sys.argv) > 1 else "http://10.42.0.41:8080/?out_fmt=stream"
dmn_prt = int(sys.argv[2]) if len(sys.argv) > 2 else 8074
chr_lim = 0
chr_deb = 2.5
mem_coda = collections.deque(maxlen=60)
buf_arm = collections.deque(maxlen=35)
sys_lck = threading.Lock()
req_rcl = False

# --- Photogrammetric Physical Constants (44.0 mm Equatorial Bell Standard) ---
cas_dia_mm = 44.0
cam_dst_mm = 550.0
cas_rad_px = 39
foc_k_rad = 39.0 * cam_dst_mm

# --- Application Layer Variables (Spanish abbreviated) ---
reg_arc = "/opt/1wise/pecks/pendulum.log"
cab_lim = b"boundary_1wise_x"

# Bell Search ROI (covers center through Y=540, excludes millet bundle on far right)
zon_x1, zon_y1 = 300, 120
zon_x2, zon_y2 = 950, 540
umb_mrg_mm = 15.0

# Windchime Search ROI (left flank for 35cm wok & 22cm white ladle handle)
zon_srt = (0, 120, 320, 510)
col_azl = (255, 140, 0)
col_roj = (0, 0, 255)
ang_srt = 36.0
dis_arm = 0.0
umb_trb = 0.45

cnt_evn = 0
ult_evn = 0.0
ult_trb = 0.0
ult_pnd = b"0|0,0,0|0,0,0|0,0,0|0,0,0|0|0|0|0|0.0|0.00|0|0.00"

# Coupled-pendulum state
flt_sx, flt_sy = 105.0, 190.0
flt_rad_wok = 92.0
flt_lx = 100.0
flt_acuc = 0.0
flt_ang = 36.0
ini_wnd = False


def gen_krn_cas(rad_px: int = 39) -> tuple:
    """Builds the 3-part silhouette, shadow-cutoff, and radial gradient kernels for the 44mm bell."""
    tam_k = (rad_px * 2) + 36
    ctr_x = tam_k // 2
    ctr_y = (tam_k // 2) + 4
    grd_y, grd_x = np.ogrid[:tam_k, :tam_k]
    dx = (grd_x - ctr_x).astype(np.float32)
    dy = (grd_y - ctr_y).astype(np.float32)
    dst_r = np.hypot(dx, dy) + 1e-5

    rng_w = np.exp(-0.5 * ((dst_r - float(rad_px)) / 2.2) ** 2).astype(np.float32)
    rng_w[dst_r < (rad_px - 6)] = 0.0
    rng_w[dst_r > (rad_px + 6)] = 0.0
    krn_nx = (dx / dst_r) * rng_w
    krn_ny = (dy / dst_r) * rng_w
    nrm_f = float(np.sum(rng_w)) + 1e-5
    krn_nx /= nrm_f
    krn_ny /= nrm_f

    krn_sil = np.zeros((tam_k, tam_k), dtype=np.float32)
    msk_body = (dst_r <= (rad_px - 2)) & (np.abs(dy) > 4.0)
    msk_lug = (dy >= -(rad_px + 13)) & (dy <= -(rad_px - 2)) & (np.abs(dx) <= 8.0)
    msk_out = (dst_r >= (rad_px + 5)) & (dst_r <= (rad_px + 15))

    krn_sil[msk_body] = 1.0 / max(1.0, float(np.sum(msk_body)))
    krn_sil[msk_lug] = 0.25 / max(1.0, float(np.sum(msk_lug)))
    krn_sil[msk_out] = -1.15 / max(1.0, float(np.sum(msk_out)))

    krn_eq = np.zeros((tam_k, tam_k), dtype=np.float32)
    msk_eq = (dst_r <= (rad_px - 4)) & (np.abs(dy) <= 3.5)
    krn_eq[msk_eq] = 1.0 / max(1.0, float(np.sum(msk_eq)))

    return krn_nx, krn_ny, krn_sil, krn_eq


def med_rad_subpx(brd_nrm: np.ndarray, cx_rel: int, cy_rel: int, r_ant: float) -> float:
    """Sub-pixel polar radius estimator for 3D Z-depth calculation."""
    max_r = 52
    pol_map = cv2.warpPolar(
        brd_nrm, (max_r, 180), (float(cx_rel), float(cy_rel)),
        float(max_r), cv2.WARP_POLAR_LINEAR
    )
    prf_rad = np.mean(pol_map[15:165, :], axis=0)
    r_min, r_max = 33, 45
    idx_pk = int(np.argmax(prf_rad[r_min:r_max])) + r_min

    if 1 <= idx_pk < (max_r - 1):
        y1, y2, y3 = float(prf_rad[idx_pk - 1]), float(prf_rad[idx_pk]), float(prf_rad[idx_pk + 1])
        denom = (y1 - 2.0 * y2 + y3)
        off_sub = 0.5 * (y1 - y3) / denom if abs(denom) > 1e-5 else 0.0
        r_med = float(idx_pk) + float(np.clip(off_sub, -0.5, 0.5))
    else:
        r_med = float(idx_pk)

    r_clmp = float(np.clip(r_med, 34.0, 44.0))
    return (r_ant * 0.82) + (r_clmp * 0.18)


def loc_cas_geo(
    frm_bgr: np.ndarray,
    krn_nx: np.ndarray,
    krn_ny: np.ndarray,
    krn_sil: np.ndarray,
    krn_eq: np.ndarray,
    r_ant: float
) -> tuple:
    """Ambient-gated day/night 44mm bell silhouette & shadow-cutoff detector."""
    roi_gry = cv2.cvtColor(frm_bgr[zon_y1:zon_y2, zon_x1:zon_x2], cv2.COLOR_BGR2GRAY)
    roi_sue = cv2.GaussianBlur(roi_gry, (5, 5), 1.2)
    gry_f = roi_sue.astype(np.float32)

    bg_loc = cv2.GaussianBlur(gry_f, (81, 81), 0)
    shd_cut = np.clip((bg_loc - gry_f) / 65.0, -1.0, 1.8)

    gx = cv2.Scharr(roi_sue, cv2.CV_32F, 1, 0)
    gy = cv2.Scharr(roi_sue, cv2.CV_32F, 0, 1)
    mag_brd = cv2.magnitude(gx, gy)
    med_loc = cv2.GaussianBlur(mag_brd, (35, 35), 0) + 12.0

    gx_nrm = gx / med_loc
    gy_nrm = gy / med_loc
    brd_nrm = mag_brd / med_loc

    scr_sil = cv2.filter2D(shd_cut, cv2.CV_32F, krn_sil)
    div_out = cv2.filter2D(gx_nrm, cv2.CV_32F, krn_nx) + cv2.filter2D(gy_nrm, cv2.CV_32F, krn_ny)
    eq_lum = cv2.filter2D(np.clip((gry_f - 75.0) / 110.0, 0.0, 1.5), cv2.CV_32F, krn_eq)

    v_strp = cv2.GaussianBlur(
        (np.abs(gx_nrm) * np.clip(bg_loc - gry_f, 0.0, 100.0) / 70.0), (7, 35), 0
    )
    map_chn = np.zeros_like(scr_sil)
    off_chn = cas_rad_px + 14
    map_chn[off_chn:, :] = v_strp[:-off_chn, :] * 0.65

    # Ambient-gated polarity: dark-on-bright by day (rejects sunlit tree gaps), bright-on-dark at night
    lum_med = float(np.median(gry_f))
    if lum_med > 55.0:
        scr_tot = (np.clip(scr_sil, 0.0, 2.5) * 1.75) + (np.clip(div_out, 0.0, 2.0) * 1.00) + (eq_lum * 0.30) + map_chn
    else:
        scr_tot = (np.clip(-scr_sil, 0.0, 2.5) * 1.75) + (np.clip(-div_out, 0.0, 2.0) * 1.00) + (eq_lum * 0.50) + map_chn

    y_cut = max(0, 515 - zon_y1)
    scr_tot[y_cut:, :] = -1.0

    mrg_b = cas_rad_px + 6
    scr_tot[:mrg_b, :] = -1.0
    scr_tot[:, :mrg_b] = -1.0
    scr_tot[:, -mrg_b:] = -1.0

    _, max_scr, _, max_loc = cv2.minMaxLoc(scr_tot)
    cx_rel, cy_rel = max_loc[0], max_loc[1]
    cx = zon_x1 + cx_rel
    cy = zon_y1 + cy_rel

    fit_val = float(np.clip(max_scr * 0.45, 0.0, 0.99))
    r_sub = med_rad_subpx(brd_nrm, cx_rel, cy_rel, r_ant) if fit_val > 0.14 else r_ant

    return cx, cy, r_sub, fit_val


def loc_srt_arm(frm_bgr: np.ndarray) -> tuple:
    """
    Physical Coupled-Pendulum Tracker v4.4.0 (Zero Motion-Blur):
      - Wok diameter: 35 cm (~185 px -> 1.9 mm/px)
      - White ladle handle: 22 cm (~115 px)
      - Ceiling suspension: 60 cm (~315 px above wok center)
    """
    global flt_sx, flt_sy, flt_rad_wok, flt_lx, flt_acuc, flt_ang, ini_wnd
    x1, y1, x2, y2 = zon_srt
    roi_bgr = frm_bgr[y1:y2, x1:x2]
    roi_gry = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
    roi_sue = cv2.GaussianBlur(roi_gry, (5, 5), 1.0)
    h_r, w_r = roi_sue.shape

    b_ch, g_ch, r_ch = cv2.split(roi_bgr)
    wrm_map = cv2.GaussianBlur(r_ch.astype(np.float32) - g_ch.astype(np.float32), (7, 7), 1.2)

    # 1. Fast Wok Centroid (35 cm round pan, no temporal smear)
    roi_wrm = wrm_map[30:315, 2:280]
    msk_pan = (roi_wrm > 9.5).astype(np.uint8) * 255
    krn_cls = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 17))
    krn_opn = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    msk_pan = cv2.morphologyEx(msk_pan, cv2.MORPH_CLOSE, krn_cls)
    msk_pan = cv2.morphologyEx(msk_pan, cv2.MORPH_OPEN, krn_opn)
    cnts_p, _ = cv2.findContours(msk_pan, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    raw_sx, raw_sy = flt_sx, flt_sy
    raw_rad = flt_rad_wok
    best_cnt = None
    best_area = 0.0

    if cnts_p:
        for c in cnts_p:
            area = cv2.contourArea(c)
            if 1000.0 < area < 45000.0 and area > best_area:
                best_area = area
                best_cnt = c

    if best_cnt is not None:
        mom = cv2.moments(best_cnt)
        if mom["m00"] > 0:
            cx_m = (mom["m10"] / mom["m00"]) + 2.0
            cy_m = (mom["m01"] / mom["m00"]) + 30.0
            std_x = math.sqrt(max(1.0, mom["mu20"] / mom["m00"]))
            est_w = std_x * 3.46
            if est_w < 105.0:
                missing_w = 148.0 - est_w
                raw_sx = cx_m - (missing_w * 0.35)
                raw_sy = cy_m - (missing_w * 0.12)
                raw_rad = 84.0
            else:
                raw_sx = cx_m
                raw_sy = cy_m
                raw_rad = float(np.clip(est_w * 0.52, 74.0, 92.0))

    if not ini_wnd or math.hypot(raw_sx - flt_sx, raw_sy - flt_sy) > 45.0:
        flt_sx, flt_sy = raw_sx, raw_sy
        flt_rad_wok = raw_rad
        ini_wnd = True
    else:
        flt_sx = (flt_sx * 0.45) + (raw_sx * 0.55)
        flt_sy = (flt_sy * 0.45) + (raw_sy * 0.55)
        flt_rad_wok = (flt_rad_wok * 0.85) + (raw_rad * 0.15)

    sx_rel, sy_rel = flt_sx, flt_sy
    elp_pan = ((sx_rel, sy_rel), (flt_rad_wok * 1.80, flt_rad_wok * 2.00), -8.0)

    # 2. Direct White Ladle Handle Segmentation (22 cm ~ 115 px elongated white bar)
    ix1 = max(5, int(round(sx_rel - 75)))
    ix2 = min(w_r - 5, int(round(sx_rel + 45)))
    iy1 = max(5, int(round(sy_rel - 125)))
    iy2 = min(h_r - 10, int(round(sy_rel + 55)))

    occ_cuc = True
    lx_top_rel, ly_top = flt_lx, float(iy1 + 10)
    lx_bot_rel, ly_bot = flt_lx, float(min(h_r - 12, iy1 + 125))
    ang_cuc = flt_acuc

    if (ix2 - ix1) > 20 and (iy2 - iy1) > 40:
        sub_g = roi_sue[iy1:iy2, ix1:ix2]
        bg_c = cv2.GaussianBlur(sub_g, (31, 31), 0)
        dif_c = sub_g.astype(np.float32) - bg_c.astype(np.float32)
        msk_c = ((dif_c > 18.0) & (sub_g > 85)).astype(np.uint8) * 255
        msk_c = cv2.morphologyEx(msk_c, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 9)))
        msk_c = cv2.morphologyEx(msk_c, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 5)))
        cnts_c, _ = cv2.findContours(msk_c, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        best_c = None
        best_scr_c = 0.0
        for c in cnts_c:
            area_c = cv2.contourArea(c)
            if 120.0 < area_c < 3500.0:
                (_, _), (rw, rh), _ = cv2.minAreaRect(c)
                lng = max(rw, rh)
                sht = max(1.0, min(rw, rh))
                asp = lng / sht
                if lng > 38.0 and asp > 2.6:
                    scr_c = lng * asp
                    if scr_c > best_scr_c:
                        best_scr_c = scr_c
                        best_c = c

        if best_c is not None:
            occ_cuc = False
            vx, vy, x0, y0 = cv2.fitLine(best_c, cv2.DIST_L2, 0, 0.01, 0.01)
            f_vx, f_vy = float(vx[0]), float(vy[0])
            if f_vy < 0:
                f_vx, f_vy = -f_vx, -f_vy
            raw_acuc = math.degrees(math.atan2(f_vx, f_vy))
            raw_acuc = float(np.clip(raw_acuc, -35.0, 35.0))

            flt_acuc = (flt_acuc * 0.35) + (raw_acuc * 0.65)
            ang_cuc = flt_acuc

            cx_c = ix1 + float(x0[0])
            cy_c = iy1 + float(y0[0])
            flt_lx = (flt_lx * 0.35) + (cx_c * 0.65)

            half_l = 57.5  # 22 cm handle = ~115 px -> +/-57.5 px from center
            rad_c = math.radians(ang_cuc)
            lx_top_rel = flt_lx - math.sin(rad_c) * half_l
            ly_top = cy_c - math.cos(rad_c) * half_l
            lx_bot_rel = flt_lx + math.sin(rad_c) * half_l
            ly_bot = cy_c + math.cos(rad_c) * half_l

    # 3. Pan Handle Tilt Vector
    r_vec = np.arange(75.0, 185.0, 4.0, dtype=np.float32)
    ang_cand = np.linspace(10.0, 48.0, 77, dtype=np.float32)
    scr_bar = np.zeros_like(ang_cand)

    for idx_a, a_deg in enumerate(ang_cand):
        a_rad = math.radians(float(a_deg))
        ux, uy = math.sin(a_rad), math.cos(a_rad)
        px, py = -uy, ux

        cx_r = np.clip(np.round(sx_rel + ux * r_vec).astype(int), 0, w_r - 1)
        cy_r = np.clip(np.round(sy_rel + uy * r_vec).astype(int), 0, h_r - 1)
        lx1_r = np.clip(np.round(sx_rel + ux * r_vec + px * 11.0).astype(int), 0, w_r - 1)
        ly1_r = np.clip(np.round(sy_rel + uy * r_vec + py * 11.0).astype(int), 0, h_r - 1)
        lx2_r = np.clip(np.round(sx_rel + ux * r_vec - px * 11.0).astype(int), 0, w_r - 1)
        ly2_r = np.clip(np.round(sy_rel + uy * r_vec - py * 11.0).astype(int), 0, h_r - 1)

        val_in = float(np.mean(roi_sue[cy_r, cx_r]))
        val_out = 0.5 * float(np.mean(roi_sue[ly1_r, lx1_r]) + np.mean(roi_sue[ly2_r, lx2_r]))
        scr_bar[idx_a] = (val_in - val_out) - abs(float(a_deg) - 24.0) * 0.15

    idx_best = int(np.argmax(scr_bar))
    raw_ang = float(ang_cand[idx_best])
    flt_ang = (flt_ang * 0.45) + (raw_ang * 0.55)
    ang_act = flt_ang

    rad_best = math.radians(ang_act)
    mx_rel = sx_rel + math.sin(rad_best) * 165.0
    my_rel = sy_rel + math.cos(rad_best) * 165.0

    # 4. Coupled-Pendulum Harmonic Dissociation (60 cm ceiling swing vs 22 cm independent ladle swing)
    if not occ_cuc:
        buf_arm.append((sx_rel, ang_cuc, flt_lx - sx_rel, ang_act))

    if len(buf_arm) >= 8 and not occ_cuc:
        arr_b = np.array(buf_arm, dtype=np.float32)
        dx_wok = arr_b[:, 0] - float(np.mean(arr_b[:, 0]))
        ang_techo = np.degrees(np.arctan2(dx_wok, 315.0))  # 60 cm ceiling pendulum angle
        ang_rel = arr_b[:, 1] - ang_techo                 # Independent ladle angle relative to ceiling swing

        std_rel = float(np.std(ang_rel))
        v_tlt = np.diff(ang_techo)
        v_cuc = np.diff(arr_b[:, 1])
        std_vt = float(np.std(v_tlt))
        std_vc = float(np.std(v_cuc))

        tur_amp = float(np.clip((std_rel - 1.20) / 3.5, 0.0, 1.0))
        if std_vt > 0.25 and std_vc > 0.30:
            cor_v = float(np.sum((v_tlt - np.mean(v_tlt)) * (v_cuc - np.mean(v_cuc))))
            cor_v /= (len(v_tlt) * std_vt * std_vc + 1e-5)
            des_fas = 1.0 - min(1.0, abs(cor_v))
        else:
            des_fas = 1.0 if std_rel > 1.50 else 0.0

        dis_raw = tur_amp * (0.40 + 0.60 * des_fas)
    else:
        dis_raw = 0.0

    sx_abs, sy_abs = int(round(x1 + sx_rel)), int(round(y1 + sy_rel))
    lx_top_abs, lx_bot_abs = int(round(x1 + lx_top_rel)), int(round(x1 + lx_bot_rel))
    ly_top_abs, ly_bot_abs = int(round(y1 + ly_top)), int(round(y1 + ly_bot))
    mx_abs, my_abs = int(round(x1 + mx_rel)), int(round(y1 + my_rel))

    return sx_abs, sy_abs, lx_top_abs, lx_bot_abs, ly_top_abs, ly_bot_abs, mx_abs, my_abs, ang_act, dis_raw, elp_pan, occ_cuc


def iter_mjpeg_frames(url: str):
    """Stream reader extracting raw JPEG frames from minimaqui HTTP MJPEG stream."""
    req = urllib.request.Request(url, headers={"User-Agent": "1wise-Excalibur-CV/4.4.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        buf = bytearray()
        while True:
            chunk = resp.read(32768)
            if not chunk:
                break
            buf.extend(chunk)
            while True:
                soi = buf.find(b"\xff\xd8")
                if soi == -1:
                    if len(buf) > 65536:
                        del buf[:-2]
                    break
                eoi = buf.find(b"\xff\xd9", soi + 2)
                if eoi == -1:
                    if soi > 0:
                        del buf[:soi]
                    break
                jpg_bytes = bytes(buf[soi:eoi + 2])
                del buf[:eoi + 2]
                arr = np.frombuffer(jpg_bytes, dtype=np.uint8)
                frm = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if frm is not None:
                    yield frm


def cv_excalibur_wrk():
    global cnt_evn, ult_evn, ult_trb, ult_pnd, ang_srt, dis_arm, req_rcl, ini_wnd
    os.makedirs(os.path.dirname(reg_arc), exist_ok=True)
    krn_nx, krn_ny, krn_sil, krn_eq = gen_krn_cas(cas_rad_px)

    ancl_x, ancl_y, ancl_r = 775.0, 435.0, 39.0
    pos_x, pos_y, rad_act = 775, 435, 39.0
    ant_x, ant_y, ant_z = 775, 435, cam_dst_mm
    ant_ts = time.time()
    ini_lck = False
    frm_shift_cnt = 0

    while True:
        try:
            print(f"[+] Excalibur Coupled-Pendulum CV Engine v4.4.0 connecting to {src_url} ...")
            for frm_bgr in iter_mjpeg_frames(src_url):
                if req_rcl:
                    ini_lck = False
                    ini_wnd = False
                    buf_arm.clear()
                    req_rcl = False
                    frm_shift_cnt = 0

                chr_ts = time.time()
                dlt_t = max(0.001, chr_ts - ant_ts)

                det_x, det_y, det_r, fit_geo = loc_cas_geo(
                    frm_bgr, krn_nx, krn_ny, krn_sil, krn_eq, rad_act
                )

                if fit_geo > 0.14:
                    pos_x, pos_y, rad_act = det_x, det_y, det_r
                    if not ini_lck:
                        ancl_x, ancl_y, ancl_r = float(pos_x), float(pos_y), float(rad_act)
                        ant_x, ant_y = pos_x, pos_y
                        ant_z = foc_k_rad / ancl_r
                        ini_lck = True

                sx, sy, lx_top, lx_bot, ly_top, ly_bot, mx, my, ang_raw, dis_raw, elp_pan, occ_cuc = loc_srt_arm(frm_bgr)
                ang_srt = ang_raw
                dis_arm = (dis_arm * 0.78) + (dis_raw * 0.22)

                trb_alr = 1 if dis_arm >= umb_trb else 0
                if trb_alr and (chr_ts - ult_trb) >= chr_deb:
                    ult_trb = chr_ts
                    ts_iso = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(chr_ts))
                    msj_trb = f"[{ts_iso}] TURBULENCE ALARM! DH={dis_arm:.2f} (Tilt={ang_srt:+.1f}deg)\n"
                    sys.stdout.write(msj_trb)
                    sys.stdout.flush()
                    with open(reg_arc, "a", encoding="utf-8") as f_log:
                        f_log.write(msj_trb)

                esc_act = cas_dia_mm / (2.0 * ancl_r)
                z_act_mm = foc_k_rad / max(30.0, rad_act)
                z_anc_mm = foc_k_rad / max(30.0, ancl_r)

                dx_mm = (pos_x - ancl_x) * esc_act
                dy_mm = (pos_y - ancl_y) * esc_act
                dz_mm = z_act_mm - z_anc_mm

                vx_mms = ((pos_x - ant_x) * esc_act) / dlt_t
                vy_mms = ((pos_y - ant_y) * esc_act) / dlt_t
                vz_mms = (z_act_mm - ant_z) / dlt_t

                des_2d_mm = math.hypot(dx_mm, dy_mm)
                des_3d_mm = math.sqrt(dx_mm**2 + dy_mm**2 + dz_mm**2)

                if des_2d_mm > 25.0:
                    frm_shift_cnt += 1
                    if frm_shift_cnt >= 15:
                        ancl_x, ancl_y, ancl_r = float(pos_x), float(pos_y), float(rad_act)
                        buf_arm.clear()
                        frm_shift_cnt = 0
                else:
                    frm_shift_cnt = 0

                ant_x, ant_y, ant_z = pos_x, pos_y, z_act_mm
                ant_ts = chr_ts

                fac_vnt = float(np.clip(dis_arm / umb_trb, 0.0, 2.5))
                eff_mrg_mm = umb_mrg_mm * (1.0 + 2.5 * fac_vnt) if trb_alr else umb_mrg_mm

                if des_2d_mm < eff_mrg_mm:
                    ancl_x = (ancl_x * 0.96) + (pos_x * 0.04)
                    ancl_y = (ancl_y * 0.96) + (pos_y * 0.04)
                    ancl_r = (ancl_r * 0.94) + (rad_act * 0.06)
                    est_alr = 0
                    col_hud = (0, 255, 0)
                    est_txt = (
                        f"IDLE | dX:{dx_mm:+.1f} dY:{dy_mm:+.1f} | 3D:{des_3d_mm:.1f}mm | "
                        f"W-Eff:{fac_vnt:.2f}x | Ev:{cnt_evn}"
                    )
                else:
                    if trb_alr:
                        est_alr = 0
                        col_hud = (0, 165, 255)
                        est_txt = f"WIND BUFFET (Suppressed) | dX:{dx_mm:+.1f} dY:{dy_mm:+.1f} | W-Eff:{fac_vnt:.2f}x"
                    else:
                        est_alr = 1
                        col_hud = (0, 0, 255)
                        ancl_x = (ancl_x * 0.99) + (pos_x * 0.01)
                        ancl_y = (ancl_y * 0.99) + (pos_y * 0.01)
                        ancl_r = (ancl_r * 0.99) + (rad_act * 0.01)

                        if (chr_ts - ult_evn) >= chr_deb:
                            ult_evn = chr_ts
                            cnt_evn += 1
                            ts_iso = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(chr_ts))
                            msj_log = (
                                f"[{ts_iso}] BIRD EVENT #{cnt_evn} | 3D={des_3d_mm:.1f}mm "
                                f"(dX={dx_mm:+.1f}, dY={dy_mm:+.1f}) W-Eff={fac_vnt:.2f}x\n"
                            )
                            sys.stdout.write(msj_log)
                            sys.stdout.flush()
                            with open(reg_arc, "a", encoding="utf-8") as f_log:
                                f_log.write(msj_log)

                        est_txt = f"BIRD EVENT #{cnt_evn}! | dX:{dx_mm:+.1f} dY:{dy_mm:+.1f} | 3D:{des_3d_mm:.1f}mm"

                fit_pct = int(fit_geo * 100)
                pnd_pld = (
                    f"{chr_ts:.6f}|{pos_x},{pos_y},{rad_act:.2f}|"
                    f"{ancl_x:.2f},{ancl_y:.2f},{ancl_r:.2f}|"
                    f"{dx_mm:.2f},{dy_mm:.2f},{dz_mm:.2f}|"
                    f"{vx_mms:.1f},{vy_mms:.1f},{vz_mms:.1f}|"
                    f"{des_3d_mm:.2f}|{fit_pct}|{est_alr}|{cnt_evn}|"
                    f"{ang_srt:.1f}|{dis_arm:.2f}|{trb_alr}|{fac_vnt:.2f}"
                ).encode("ascii")

                ax, ay = int(ancl_x), int(ancl_y)
                umb_px = int(eff_mrg_mm / esc_act)
                cv2.circle(frm_bgr, (ax, ay), umb_px, (255, 255, 0) if not trb_alr else (0, 165, 255), 1, cv2.LINE_AA)
                cv2.circle(frm_bgr, (pos_x, pos_y), int(round(rad_act)), col_hud, 2, cv2.LINE_AA)
                cv2.drawMarker(frm_bgr, (pos_x, pos_y), col_hud, cv2.MARKER_CROSS, 10, 1)
                cv2.line(frm_bgr, (ax, ay), (pos_x, pos_y), col_hud, 1, cv2.LINE_AA)

                col_wnd = col_roj if trb_alr else col_azl
                if elp_pan is not None:
                    (ex, ey), (ew, eh), e_ang = elp_pan
                    if ew > 15 and eh > 15:
                        cv2.ellipse(
                            frm_bgr,
                            ((float(ex) + float(zon_srt[0]), float(ey) + float(zon_srt[1])),
                             (float(ew), float(eh)), float(e_ang)),
                            col_wnd, 2, cv2.LINE_AA
                        )
                else:
                    cv2.circle(frm_bgr, (sx, sy), 88, col_wnd, 2, cv2.LINE_AA)

                t_rad = math.radians(ang_srt)
                bx1 = int(round(sx - math.cos(t_rad) * 56))
                by1 = int(round(sy + math.sin(t_rad) * 56))
                bx2 = int(round(sx + math.cos(t_rad) * 56))
                by2 = int(round(sy - math.sin(t_rad) * 56))
                cv2.line(frm_bgr, (bx1, by1), (bx2, by2), col_wnd, 2, cv2.LINE_AA)

                cv2.line(frm_bgr, (sx, sy), (mx, my), col_wnd, 2, cv2.LINE_AA)
                cv2.circle(frm_bgr, (mx, my), 4, col_wnd, -1, cv2.LINE_AA)

                col_cuc = (110, 110, 90) if occ_cuc else (255, 255, 0)
                cv2.line(frm_bgr, (lx_top, ly_top), (lx_bot, ly_bot), col_cuc, 2 if occ_cuc else 3, cv2.LINE_AA)
                cv2.circle(frm_bgr, (lx_top, ly_top), 4, col_cuc, -1, cv2.LINE_AA)
                cv2.circle(frm_bgr, (lx_bot, ly_bot), 3, col_cuc, -1, cv2.LINE_AA)

                fps_act = 1.0 / dlt_t
                wnd_txt = f"| WND Tilt:{ang_srt:+.1f}d DH:{dis_arm:.2f} | {fps_act:.1f}fps" + (" [TURB!]" if trb_alr else "")
                cv2.rectangle(frm_bgr, (14, 10), (1260, 46), (0, 0, 0), -1)
                cv2.putText(frm_bgr, est_txt, (22, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.52, col_hud, 2, cv2.LINE_AA)
                cv2.putText(frm_bgr, wnd_txt, (790, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.48, col_wnd, 2, cv2.LINE_AA)

                ok_jpg, buf_jpg = cv2.imencode(".jpg", frm_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                if ok_jpg:
                    img_crp = buf_jpg.tobytes()
                    with sys_lck:
                        ult_pnd = pnd_pld
                        mem_coda.append((chr_ts, img_crp, pnd_pld))

        except Exception as val_err:
            sys.stderr.write(f"[!] Excalibur CV stream error: {val_err}. Reconnecting in 2s...\n")
            time.sleep(2)


class MjpegStreamSrv(BaseHTTPRequestHandler):
    def do_GET(self):
        global req_rcl
        qry_prs = parse_qs(urlparse(self.path).query)
        out_fmt = qry_prs.get("out_fmt", ["stream"])[0]

        if out_fmt == "recal":
            req_rcl = True
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"OK: Recalibrating bell and wok anchors on next frame.\n")
            return

        if out_fmt == "status":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            with sys_lck:
                q_len = len(mem_coda)
                pnd_str = ult_pnd.decode("ascii")
            self.wfile.write(f"Source: {src_url} | Frames: {q_len} | Telemetry: {pnd_str}\n".encode())
            return

        if out_fmt == "view":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            htm_rsp = (
                b"<!DOCTYPE html><html><head><meta charset='utf-8'>"
                b"<title>1wise Excalibur Live CV</title>"
                b"<style>body{margin:0;background:#000;overflow:hidden;display:flex;"
                b"justify-content:center;align-items:center;height:100vh;cursor:none;}"
                b"img{width:100vw;height:100vh;object-fit:contain;}</style></head>"
                b"<body><img src='/?out_fmt=stream'></body></html>"
            )
            self.wfile.write(htm_rsp)
            return

        self.send_response(200)
        self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary=--{cab_lim.decode()}")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Connection", "close")
        self.end_headers()

        ult_ts = 0.0
        try:
            while True:
                itm_sel = None
                with sys_lck:
                    if mem_coda and mem_coda[-1][0] > ult_ts:
                        itm_sel = mem_coda[-1]

                if itm_sel:
                    ult_ts, img_crp, pnd_pld = itm_sel
                    cab_pkt = (
                        b"--" + cab_lim + b"\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        b"Content-Length: " + str(len(img_crp)).encode() + b"\r\n"
                        b"X-1wise-Pendulum: " + pnd_pld + b"\r\n\r\n"
                    )
                    self.wfile.write(cab_pkt + img_crp + b"\r\n")
                    self.wfile.flush()
                else:
                    time.sleep(0.004)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    ThreadingHTTPServer.allow_reuse_address = True
    t_cap = threading.Thread(target=cv_excalibur_wrk, daemon=True)
    t_cap.start()
    print(f"[*] 1wise Excalibur Coupled-Pendulum Dual CV Engine v4.4.0 on 0.0.0.0:{dmn_prt} <- {src_url}")
    srv_inst = ThreadingHTTPServer(("0.0.0.0", dmn_prt), MjpegStreamSrv)
    try:
        srv_inst.serve_forever()
    except KeyboardInterrupt:
        srv_inst.server_close()
