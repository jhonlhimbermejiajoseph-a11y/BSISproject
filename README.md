# Barangay Medicine Request & Inventory System

A desktop app for a barangay health center. It tracks medicine stock, records deliveries,
handles prescriptions from the Check-up doctor, and lets the Barangay Health Worker (BHW) dispense
medicine with the right subsidy. Built with **Python, Tkinter and SQLite** as a Data Structures and
Algorithms (DSA) course project.

Author: **Lhimber** (BSIS, 2nd year)

## What it does

| Role | Screens | What they do |
|------|---------|--------------|
| **Check-up** (doctor) | Check-up, Medicines | Click medicine pictures to write a prescription, save it, print the slip with a QR code. No price or discount decisions. |
| **BHW** | Medicines, Prescriptions, Residents | Order medicines at checkout, or scan a prescription QR. Choose Regular price or With discount, scan the resident ID, then dispense and print the receipt. |
| **Admin** | Reports, Inventory, Deliveries, Residents, Users | Manage medicines and pictures, record deliveries (this is where stock comes from), register residents and ID cards, manage users, view reports. |

Subsidy: Senior Citizen / PWD **50%**, Low-income **80%**, Regular **0%**.

### Typical flow
1. Admin records a **delivery**. The medicine's stock goes up in **Inventory** right away.
2. The doctor writes a **prescription** in Check-up and prints the slip (QR code).
3. The customer brings the slip to the BHW, who scans it in **Prescriptions**.
4. For a discount, the BHW picks **With discount** and scans the **resident ID**. The category sets the discount.
5. **Dispense & receipt**: stock is deducted (earliest expiry first), and the sale is recorded and shown in Reports.

## Data structures and algorithms used

All are written by hand in `src/dsa/`, with no library shortcuts.

| Structure / algorithm | File | Used for |
|-----------------------|------|----------|
| Hash Table | `hash_table.py` | Fast lookup by resident ID, SKU, medicine code |
| Min-Heap | `min_heap.py` | FEFO: pick the batch that expires first |
| Merge Sort (stable) | `merge_sort.py` | Sorting tables and reports |
| Binary Search Tree | `bst.py` | Searching medicines by name (built balanced) |
| Stack | `stack.py` | Undo in the Check-up prescription |
| Queue | `queue.py` | Request queue (implemented and tested; not used by any screen) |

Stock is the sum of **unexpired batches**. Expired batches are never counted or dispensed.

## Requirements

- Python 3.12
- Packages: `pillow`, `opencv-python`, `qrcode`, `tkinterdnd2` (optional, for drag and drop of pictures)

## Setup and run

With uv (recommended):

```
uv sync
uv add opencv-python qrcode tkinterdnd2
uv run main.py
```

Or with pip:

```
pip install pillow opencv-python qrcode tkinterdnd2
python main.py
```

The database file `barangay_medicine.db` is created automatically on first run and saved
automatically. A new database starts **empty**, with only the three login accounts.

### Demo accounts

| Role | Username | Password |
|------|----------|----------|
| Admin | `admin` | `admin123` |
| BHW | `bhw` | `bhw123` |
| Check-up | `checkup` | `checkup123` |

Change these before using the system for real.

### Sample data (optional)

```
python load_sample_data.py
```

Adds 14 medicines, 16 batches (including an expired batch, low-stock items, and items expiring soon)
and 12 residents. It is safe to run twice. The files are in `sample_data/` (CSV and JSON).

To give out-of-stock medicines some stock for testing:

```
python stock_up_empty.py
```

## Tests

```
python -m unittest discover -s tests -v
```

24 unit tests cover the data structures (BST, Hash Table, Merge Sort, Min-Heap, Queue, Stack).

## Project structure

```
BSIsproject/
├── main.py                  # starts the app
├── load_sample_data.py      # optional demo data
├── stock_up_empty.py        # optional: stock for empty medicines
├── sample_data/             # CSV / JSON sample dataset
├── assets/                  # medicine pictures, resident photos
├── receipts/                # printed slips and receipts
├── tests/test_dsa.py        # unit tests
└── src/
    ├── app.py               # main window, roles, navigation
    ├── dsa/                 # hand-written data structures
    ├── ui/                  # screens (Tkinter)
    └── utils/               # database, FEFO, subsidy, receipts, QR, ID cards
```

## Notes

- Deleting a medicine or resident is **permanent**. Deleting a medicine also removes its batches and sales records.
- Stock only comes from **Deliveries**. Adding a medicine does not add stock.
- Pictures can be added by dragging a file, pasting (Ctrl+V), or choosing a file.
- Resident and prescription QR codes can be scanned with a USB scanner (it types the code) or the camera.
