# HAL TEC Form Generator — Offline LAN Setup

## What this version does

One computer acts as the local server. Other computers on the same company LAN open the application in Chrome or Edge. Internet access is not required.

- Website address on this computer: `http://localhost:8765`
- Current LAN address: `http://10.9.2.63:8765`
- Shared template database: `data/tec_forms.db`
- Automatic startup backups: `backups/`

## Start the website

1. On the server computer, double-click `start_lan_server.bat`.
2. Keep the server window open.
3. Open `http://localhost:8765` on the server computer. This opens the responsive dashboard.
4. On another computer connected to the same LAN, open `http://10.9.2.63:8765`.

If the LAN address changes, use the LAN address displayed in the server window.

## TEC evaluation

The **TEC evaluation** module uses the packages listed in `requirements.txt`. On a new server, install them with `python -m pip install -r requirements.txt` from the application directory.

Upload completed vendor PDFs for the same tender and item, then choose **Generate preview**. The comparison includes the vendor's remarks and required-document commitments. An explicit **Not Complied** gives **Not Acceptable**. Queries, unanswered specifications and missing document commitments require TEC review. The committee can resolve **Review Required** in the preview before downloading Excel. **Save evaluation** stores the displayed decision under the tender name and number. Reopen it from **Saved TEC evaluations**.

## Template storage

Templates created through the LAN website are stored centrally in the SQLite database. They are shared by all LAN users and are not dependent on browser history or site data. A database backup is created each time the server starts.

Enter a tender number to save a form to **Form history**. **Save draft to history** saves an editable draft under that tender number. Add at least one required document before issuing. **Issue & store PDF** saves an Issued version with the fillable PDF and its checksum, then downloads a copy. Search by tender number in **Form history** to reopen the form or retrieve its stored PDF.

Draft forms are still saved privately in each user's browser. They are not shared between computers.

## Important operating notes

- The server computer must remain switched on and connected to the company LAN.
- Do not delete the `data` or `backups` folders.
- Include the whole application folder in the company's normal backup process.
- If another computer cannot connect, ask IT to allow inbound TCP port `8765` on the server computer's firewall.
- This production foundation still requires company identity and role integration. The audit trail records shared access as `Local user`.
- Review `PRODUCTION_READINESS.md` before approving a company-wide rollout.
