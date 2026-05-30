# Hardware RFID Setup

This project uses RFID with green/red LED and buzzer feedback.

## Database Isolation

This hardware-based SDPROJECT 2 copy uses its own database. Do not connect it to the manual SDPROJECT Supabase database.

For now, it uses:

```text
hardware_rfid.sqlite3
```

When you create a new Supabase project for this hardware system, connect it with:

```powershell
.\connect_supabase.ps1 -DatabaseUrl "PASTE-NEW-HARDWARE-SUPABASE-URL-HERE"
```

## Arduino Pins

- RFID reader SDA/SS: D10
- RFID reader RST: D9
- Green LED: 5
- Red LED: 4
- Buzzer: 6

Access granted feedback uses the green LED with a short beep. Access denied feedback uses the red LED with a long beep.

The Django website/listener controls the final access decision. The Arduino waits for Django to send `G` or `R`; if no feedback arrives, it does not show a false red denial.

## Sketch To Upload

Upload this Arduino sketch:

```text
hardware/rfid_reader_buzzer/rfid_reader_buzzer.ino
```

For LED/buzzer testing without the RFID reader, upload:

```text
hardware/buzzer_serial_test/buzzer_serial_test.ino
```

## Run The System

Close the Arduino Serial Monitor first, then run:

```powershell
.\start_system_with_rfid.ps1 -RfidPort COM3
```

Open:

```text
http://127.0.0.1:8000/rfid/
```

## Test The LED/Buzzer From Django

```powershell
..\..\venv\Scripts\python.exe manage.py rfid_feedback_test --port COM3 --signal test
```

Other signals:

```powershell
..\..\venv\Scripts\python.exe manage.py rfid_feedback_test --port COM3 --signal granted
..\..\venv\Scripts\python.exe manage.py rfid_feedback_test --port COM3 --signal denied
```

## Check RFID Readiness

```powershell
..\..\venv\Scripts\python.exe manage.py rfid_readiness_check
```

This checks hardware-only mode, saved COM port, borrower RFID coverage, and item RFID coverage.

## Borrow And Return Flow

- Borrow: scan student RFID, then scan item RFID.
- Return: scan item RFID only.

Student cards and item tags must both be registered in the database.
