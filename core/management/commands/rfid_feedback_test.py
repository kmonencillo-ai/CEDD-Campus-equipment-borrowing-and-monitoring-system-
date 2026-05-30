import time

from django.core.management.base import BaseCommand, CommandError

from core.models import SystemSettings


class Command(BaseCommand):
    help = 'Send access granted/denied LED and buzzer feedback commands to the RFID reader over serial.'

    def add_arguments(self, parser):
        parser.add_argument('--port', help='Serial port, for example COM3. Defaults to SystemSettings.rfid_reader_port.')
        parser.add_argument('--baud', type=int, help='Serial baud rate. Defaults to SystemSettings.rfid_reader_baud.')
        parser.add_argument(
            '--signal',
            choices=['granted', 'denied', 'success', 'error', 'test'],
            default='test',
            help='granted sends G for green/short beep; denied sends R for red/long beep; test sends T.',
        )
        parser.add_argument('--repeat', type=int, default=1, help='Number of times to send the signal.')
        parser.add_argument('--delay', type=float, default=1.0, help='Delay in seconds between repeated signals.')

    def handle(self, *args, **options):
        try:
            import serial
        except ImportError as exc:
            raise CommandError('pyserial is required. Install dependencies from requirements.txt.') from exc

        settings_obj = SystemSettings.load()
        port = options['port'] or settings_obj.rfid_reader_port
        baud = options['baud'] or settings_obj.rfid_reader_baud
        signal = options['signal']
        repeat = max(int(options['repeat'] or 1), 1)
        delay = max(float(options['delay'] or 0), 0)

        if not port:
            raise CommandError('RFID reader port is required. Pass --port COM3 or set it in SystemSettings.')

        command = {
            'granted': 'G',
            'denied': 'R',
            'success': 'G',
            'error': 'R',
            'test': 'T',
        }[signal]

        try:
            with serial.Serial(port, baudrate=baud, timeout=1) as reader:
                time.sleep(2)
                for index in range(repeat):
                    reader.write(f'{command}\n'.encode('ascii'))
                    reader.flush()
                    self.stdout.write(f'Sent {signal} feedback to {port} at {baud} baud.')
                    if index < repeat - 1:
                        time.sleep(delay)
        except serial.SerialException as exc:
            raise CommandError(f'Could not write to {port}: {exc}') from exc
