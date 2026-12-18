"""GUI entry point for the standard Windows Python runtime (no custom PE)."""
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path


def main():
    smoke = '--smoke' in sys.argv[1:]
    # pythonw has no console. Keep failures visible without logging routine content.
    with open(os.devnull, 'w', encoding='utf-8') as sink:
        if sys.stdout is None: sys.stdout = sink
        if sys.stderr is None: sys.stderr = sink
        try:
            from evidence_gui import cli
            result = cli()
            if result not in (None, 0):
                raise RuntimeError(f'Evidence encerrou com código {result}.')
            return 0
        except Exception:
            log = Path(__file__).with_name('Evidence-inicializacao.log')
            message = 'Não foi possível iniciar o Evidence.'
            try:
                with log.open('a', encoding='utf-8') as out:
                    out.write(datetime.now().astimezone().isoformat() + '\n' + traceback.format_exc() + '\n')
                message += '\nDiagnóstico: ' + str(log)
            except OSError:
                pass
            if os.name == 'nt' and not smoke:
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, message, 'Evidence', 0x10)
            else:
                print(message, file=sys.stderr)
            return 1


if __name__ == '__main__':
    sys.exit(main())
