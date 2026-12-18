#!/usr/bin/env python3
"""Optional SDL display. The copy process owns stdin and closes it before Wine."""
import io
import os
from pathlib import Path
import select
import stat
import struct
import sys
import tempfile
import time

ROOT = Path('/userdata/system/umu/toolbox')
CONFIG = ROOT / 'config'
LIMIT = 8 * 1024 * 1024
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'


def setting(key, default):
    try:
        return (CONFIG / key).read_text().strip()
    except (OSError, UnicodeError):
        return default


def png(path):
    import pygame
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb') as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or not 33 <= info.st_size <= LIMIT:
            raise ValueError('invalid PNG size')
        data = f.read(LIMIT + 1)
    if (len(data) > LIMIT or data[:16] != b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR'
            or not all(0 < n <= 4096 for n in struct.unpack('>II', data[16:24]))):
        raise ValueError('invalid PNG or dimensions')
    return data, pygame.image.load(io.BytesIO(data), 'logo.png')


def import_logo(path):
    data, _ = png(path)
    CONFIG.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CONFIG, delete=False) as out:
        try:
            out.write(data)
            out.close()
            os.replace(out.name, CONFIG / 'splash-logo.png')
        finally:
            Path(out.name).unlink(missing_ok=True)


def display(pg):
    # Initialize just video and fonts, never audio or gamepads.
    if not os.getenv('WAYLAND_DISPLAY'):
        for folder in (os.getenv('XDG_RUNTIME_DIR'), '/var/run'):
            if folder and (Path(folder) / 'wayland-0').is_socket():
                os.environ.update(XDG_RUNTIME_DIR=folder, WAYLAND_DISPLAY='wayland-0')
                break
    if not os.getenv('DISPLAY') and Path('/tmp/.X11-unix/X0').is_socket():
        os.environ['DISPLAY'] = ':0'
    if Path('/var/lib/.Xauthority').is_file():
        os.environ.setdefault('XAUTHORITY', '/var/lib/.Xauthority')
    drivers = [os.getenv('SDL_VIDEODRIVER'), 'wayland' if os.getenv('WAYLAND_DISPLAY') else None,
               'x11' if os.getenv('DISPLAY') else None]
    for driver in dict.fromkeys(filter(None, drivers)):
        try:
            os.environ['SDL_VIDEODRIVER'] = driver
            pg.display.init()
            pg.display.set_caption('UMU')
            screen = pg.display.set_mode((0, 0), pg.FULLSCREEN)
            pg.mouse.set_visible(False)
            pg.font.init()
            print(f'umu_splash_driver={pg.display.get_driver()}', flush=True)
            return screen
        except pg.error as exc:
            print(f'umu_splash_driver_failed={driver} {exc}', file=sys.stderr)
            pg.display.quit()
    raise RuntimeError('no usable Wayland/X11 display')


def logo_surface(pg, size):
    choice = setting('splash-logo', 'toolbox')
    default = ROOT / 'scraper-assets/logo.png'
    selected = {'custom': CONFIG / 'splash-logo.png',
                'launcher': ROOT / 'media/umu-launcher.png'}.get(choice, default)
    for path in dict.fromkeys((selected, default)):
        try:
            _, logo = png(path)
            w, h = logo.get_size()
            ratio = min(size[0] * .64 / w, size[1] * .43 / h)
            return pg.transform.smoothscale(logo.convert_alpha(),
                                             (max(1, round(w * ratio)), max(1, round(h * ratio))))
        except (OSError, ValueError, pg.error, struct.error) as error:
            print(f'umu_splash_logo_ignored={error}', file=sys.stderr)
    return None


def renderer(pg, screen):
    width, height = screen.get_size()
    unit = min(width / 1280, height / 720)
    logo = logo_surface(pg, (width, height))
    font = pg.font.Font(None, max(14, round(unit * 33)))
    english = setting('language', 'fr') == 'en'
    title = 'Starting UMU' if english else 'Lancement d’UMU'
    span = round(500 * unit)
    left = (width - span) // 2
    cyan = (60, 227, 236)
    bar = pg.Rect(left, round(height * .76), span, max(3, round(unit * 7)))

    def draw(percent):
        screen.fill((4, 9, 14))
        if logo is not None:
            screen.blit(logo, logo.get_rect(center=(width // 2, round(height * .39))))
        label = font.render(title, True, (234, 241, 247))
        y = round(height * .70)
        screen.blit(label, label.get_rect(midleft=(left, y)))
        pg.draw.rect(screen, (33, 54, 65), bar, border_radius=bar.h)
        if percent is None:
            # Preflight duration is unknown until du has completed.
            x = int((time.monotonic() % 1.8) * (bar.w * .8) / 1.8)
            fill = pg.Rect(left + x, bar.y, bar.w // 5, bar.h)
        else:
            text = font.render(f'{percent} %', True, cyan)
            screen.blit(text, text.get_rect(midright=(bar.right, y)))
            fill = pg.Rect(left, bar.y, bar.w * percent // 100, bar.h)
        pg.draw.rect(screen, cyan, fill, border_radius=bar.h)
        pg.display.flip()
    return draw


def show(mode):
    preview = mode == 'preview'
    pct = None

    def read(timeout):
        nonlocal pct
        if select.select([0], [], [], max(timeout, 0))[0]:
            data = os.read(0, 4096)
            if not data:
                return False
            pct = min(100, data[-1])
        return True

    if not preview and mode != 'always':
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if not read(deadline - time.monotonic()) or pct == 100:
                return
    import pygame as pg
    try:
        if not preview and mode != 'always' and not read(0):
            return
        draw = renderer(pg, display(pg))
        start = time.monotonic()
        previous = -1
        while True:
            if any(e.type in (pg.QUIT, pg.KEYDOWN, pg.MOUSEBUTTONDOWN) for e in pg.event.get()):
                return
            if preview:
                pct = min(100, int((time.monotonic() - start) * 32))
            if pct is None or pct != previous:
                draw(pct)
                previous = pct
            if pct == 100:
                time.sleep(.13)
                return
            if preview:
                time.sleep(.035)
            elif not read(.06):
                return
    finally:
        pg.quit()


if __name__ == '__main__':
    try:
        if sys.argv[1] == 'import':
            import_logo(sys.argv[2])
        else:
            show(sys.argv[1])
    except Exception as error:
        sys.exit(f'umu_splash_unavailable={error}')
