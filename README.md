# HAL TEC — Technical Specification Form Generator

Offline, browser-based prototype for preparing native fillable PDF forms.

## Run the application
1. Extract the ZIP file completely.
2. Open the extracted `TEC_Form_Generator` folder in VS Code (optional).
3. Double-click `index.html` to open it in Chrome or Edge. No server, npm, Python or internet connection is required.
4. Alternatively, use a locally installed VS Code Live Server extension to open `index.html`.

## Offline LAN mode with shared templates
For company-wide LAN use, double-click `start_lan_server.bat` on the server computer and open `http://localhost:8765`. Other computers on the same LAN can use the address displayed in the server window. Templates are stored in `data/tec_forms.db` and a database backup is created in `backups/` whenever the server starts. See `README_LAN.md` for operating instructions.

## Files
- `index.html`: webpage structure and controls.
- `css/style.css`: layout, colours and responsive styling.
- `js/app.js`: dynamic specification rows, PDF preview and native AcroForm generation.
- `examples/sample-draft.json`: reference data for the built-in Digital Multimeter example.
- `examples/Sample_Fillable_Technical_Specification.pdf`: illustrative blank vendor response form.

## Workflow
Enter tender number, part number, product description and quantity. Add, edit or delete specification rows, choose Essential/Desirable, and preview or download the fillable PDF. Vendors should open the generated PDF in a compatible PDF reader (Adobe Acrobat Reader recommended), select Complied or Not Complied, enter remarks/deviations and save the PDF, rather than printing to PDF or scanning.

## Flexible fields, draft saving and templates
- Tender and product detail fields can be added, renamed, and deleted. Only fields marked **Mandatory** are validated and included in the final PDF; unchecked fields remain saved in the draft or template.
- Technical specification rows can be added, edited, deleted, and classified. Check **Include** to add a row to the final PDF; unchecked rows remain in the saved draft or template but are omitted from preview and download.
- The current draft is saved automatically in the browser and restored after refresh or after closing and reopening the page. Browser storage is specific to this file and browser profile; clearing site data removes it.
- Use **Save current as template** for common or reusable forms. Select a saved template and choose **Load as new form** to create an independent editable draft without changing the saved template.
- **New blank form** intentionally replaces the auto-saved draft after confirmation. Templates remain available until deleted separately.

## PDF preview (version 2)
The built-in preview displays all pages using the same layout calculations as the generated PDF, even when the browser blocks embedded PDF viewers. You can try the dropdowns and remarks fields; preview test entries are not saved. Select Open actual PDF to use your browser PDF viewer (if supported), or Download PDF and open the file in Adobe Acrobat Reader. If the preview button reports a validation error, complete all required tender/product fields and specification rows first.

## Integration
Native fields: `tender`, `part`, `qty`, `product`, `vendor_name`. Each requirement has stable ID-based fields `req_0001_compliance`, `req_0001_remarks`, `req_0001_description`, `req_0001_classification`, `req_0001_serial` (IDs vary). Read them later with a PDF parser such as pypdf or PyMuPDF. Blank compliance is not a compliant response. Verify master specifications separately; hidden/read-only fields are not tamper-proof.

## Scope and limitations
This is the standalone app with an updated offline preview, not a new backend. It supports one product per form and English/Latin text. Vendor evaluation, Excel export, authentication and direct GeM integration are outside this version. Test Adobe Acrobat Reader and the actual GeM upload/download workflow before official use; some PDF processing can flatten interactive fields. Use approved tender information only. The sample is illustrative, not an official tender.

## Vercel deployment

Import this repository with the Flask framework preset and the repository root as the root directory. Connect Neon Postgres to the project through Vercel Storage. Enable the integration for the deployment environment and check that it provides `DATABASE_URL` or `POSTGRES_URL`. Add a secret named `TEC_ACCESS_PASSWORD` in the same environment. Redeploy the latest commit and sign in with username `tec` and that password.

The application creates the tables on the first database request. Forms, issued PDF bytes and evaluations are stored in PostgreSQL. A new cloud database starts empty. The Windows LAN launcher continues to use its local SQLite database. Use separate database credentials for preview deployments if they should have separate records.
