
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager

db = SQLAlchemy()

login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.login_message = "Please log in to access the operator dashboard."
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(operator_id):
    from models import AuthorizedOperator

    return db.session.get(AuthorizedOperator, int(operator_id))
