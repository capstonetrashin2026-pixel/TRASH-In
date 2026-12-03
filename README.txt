TRASH-In UI Refresh Package

Included:
- app.py
- templates/base.html
- templates/dashboard.html
- templates/transaction_history.html
- templates/login.html
- static/css/app.css
- static/js/app.js

IMPORTANT:
1. Make a copy of your current project files before replacing anything.
2. Keep your existing extensions.py, models.py, transaction_service.py, database, and other project files.
3. Copy these files into the matching locations in your TRASH_In project.
4. Do NOT run init_db.py. Do NOT delete instance/trash_in.db.
5. This package adds a password-change route using the existing AuthorizedOperator.operator_id and password_hash fields.

Test:
    python -m py_compile app.py
    python app.py

Then test:
    /login
    /dashboard
    /transactions

Password change:
- Click the small account icon beside the operator profile in the sidebar.
- Requires current password, new password (minimum 8 characters), and confirmation.

The package assumes the existing models.py includes:
- AuthorizedOperator.operator_id, username, password_hash, is_active
- WasteTransaction, WasteCategory, WeightMeasurement, JunkshopRate
- models.current_time()
