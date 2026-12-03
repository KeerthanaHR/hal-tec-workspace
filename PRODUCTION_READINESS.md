# Production Readiness

## Implemented foundation

- Responsive routed dashboard at `/dashboard`
- Searchable form history at `/forms`
- Central form records with unique `TEC-YYYY-NNNNNN` numbers
- Immutable form versions with change notes and workflow status
- Workflow states: Draft, Under Review, Changes Requested, Approved, Issued and Archived
- Issued PDF storage with SHA-256 checksum
- Form detail and version history pages
- Shared database-backed templates
- Audit trail for forms and templates
- Central SQLite database with a backup on every server start
- Offline LAN operation with no internet dependency
- Standalone file mode retained for temporary single-computer use

## Required before formal production approval

1. Connect company Active Directory or another approved identity provider.
2. Enforce Administrator, Template Manager, Creator, Approver and Viewer roles in the API.
3. Place the application behind company-managed HTTPS.
4. Obtain IT firewall and server hardening approval.
5. Move from SQLite to SQL Server or PostgreSQL if concurrent usage is substantial.
6. Put the database, stored PDFs and backups into the corporate backup schedule.
7. Perform a documented restore test.
8. Complete user acceptance, concurrency, PDF-reader and security testing.
9. Define document retention, archival and deletion policies.
10. Replace the placeholder `Local Administrator` actor with authenticated employee identity.

The Administration page exposes these remaining requirements so the pilot cannot be mistaken for a fully approved production deployment.
