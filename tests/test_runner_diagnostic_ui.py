"""Exercise the Maintenance menu and both catalogs with a standby diagnostic."""
from pathlib import Path
import subprocess
import tempfile
import unittest


TOOLBOX = Path(__file__).resolve().parents[1] / 'toolbox'
SCRIPT = (TOOLBOX / 'umu-toolbox.sh').read_text()


def block(start, end):
    return SCRIPT[SCRIPT.index(start):SCRIPT.index(end, SCRIPT.index(start))]


class RunnerDiagnosticMenu(unittest.TestCase):
    def test_template_and_game_reports_in_both_languages(self):
        shell = '''set -eu
ROOT="$1"; TOOLBOX_LANGUAGE="$2"; LOG_DIR="$3"; CUSTOM_DIR="/test/custom runners"
choice_in="$4"; GAME="$5"; export CODE="$6"
log() { echo "$*"; }
menu_choice() {
    case "$1" in
      "$(i18n maintenance_title)")
        [[ "$*" == *"9 $(i18n runner_links_title)"* ]] || exit 1
        if [ -e "$LOG_DIR/chosen" ]; then echo 0; else touch "$LOG_DIR/chosen"; echo 9; fi ;;
      "$(i18n runner_links_title)") echo "$choice_in" ;;
      *) exit 1 ;;
    esac
}
dialog() {
    case "$*" in
      *--fselect*) echo "$GAME" ;;
      *--infobox*|*--textbox*) echo "$*" ;;
      *) exit 1 ;;
    esac
}
''' + block('load_i18n() {', 'GE_REPO=') + block(
            'runner_link_diagnostic() {', 'umu_process_active() {') + block(
            'maintenance_menu() {', 'update_toolbox() {') + 'maintenance_menu\n'
        for lang, choice, code, status in (
                ('fr', '1', 0, 'Aucune alerte'), ('en', '2', 1, 'need attention'),
                ('fr', '2', 2, 'Diagnostic incomplet')):
            with self.subTest(lang=lang, code=code), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'lang').symlink_to(TOOLBOX / 'lang')
                (root / 'helpers').mkdir()
                (root / 'helpers/diagnose-runner-links.py').write_text(
                    '''import os, sys
assert sys.flags.isolated and sys.dont_write_bytecode
print(*sys.argv[1:], sep='|')
if os.environ['CODE'] == '2':
    print('read error', file=sys.stderr)
sys.exit(int(os.environ['CODE']))
''')
                game = '/test/Street Fighter 6 [FR].wsquashfs'
                report = root / 'runner-links.log'
                report.write_text('previous')
                result = subprocess.run(['bash', '-c', shell, '_', root, lang, root,
                                         choice, game, str(code)], text=True,
                                        capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f'--textbox {report}', result.stdout)
                self.assertIn('--infobox', result.stdout)
                self.assertIn(status, result.stdout)
                self.assertNotIn('missing translation', result.stdout)
                expected = f'--lang|{lang}|--runners|/test/custom runners'
                if choice == '2':
                    expected += '|--prefix|' + game
                self.assertIn(expected, report.read_text())
                self.assertNotIn('previous', report.read_text())
                if code == 2:
                    self.assertIn('read error', report.read_text())
