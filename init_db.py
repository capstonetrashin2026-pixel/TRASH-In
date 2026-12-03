from app import app
from extensions import db
from models import Kiosk, WasteCategory, Bin


# The five accepted waste categories
CATEGORIES = [
    {
        "category_key": "plastic_bottle",
        "category_name": "Plastic Bottle",
        "valuation_method": "PerKg"
    },
    {
        "category_key": "glass_bottle",
        "category_name": "Glass Bottle",
        "valuation_method": "PerPiece"
    },
    {
        "category_key": "tin_can",
        "category_name": "Tin Can",
        "valuation_method": "PerKg"
    },
    {
        "category_key": "residual",
        "category_name": "Residual Waste",
        "valuation_method": "None"
    },
    {
        "category_key": "biodegradable",
        "category_name": "Biodegradable Waste",
        "valuation_method": "None"
    }
]


def initialize_database():
    with app.app_context():

        # Create all database tables
        db.create_all()

        # Create the initial kiosk if it does not exist
        kiosk = Kiosk.query.filter_by(
            kiosk_code="TRASH-IN-001"
        ).first()

        if kiosk is None:
            kiosk = Kiosk(
                kiosk_code="TRASH-IN-001",
                kiosk_name="TRASH-In Kiosk",
                location_description="Main kiosk"
            )
            db.session.add(kiosk)
            db.session.flush()

        # Create the five categories and their compartments
        for item in CATEGORIES:

            category = WasteCategory.query.filter_by(
                category_key=item["category_key"]
            ).first()

            if category is None:
                category = WasteCategory(
                    category_key=item["category_key"],
                    category_name=item["category_name"],
                    valuation_method=item["valuation_method"]
                )
                db.session.add(category)
                db.session.flush()

            # Create one stationary compartment per category
            existing_bin = Bin.query.filter_by(
                kiosk_id=kiosk.kiosk_id,
                category_id=category.category_id
            ).first()

            if existing_bin is None:
                new_bin = Bin(
                    kiosk_id=kiosk.kiosk_id,
                    category_id=category.category_id,
                    bin_code=f"BIN-{item['category_key'].upper()}"
                )
                db.session.add(new_bin)

        db.session.commit()

        print("\n===================================")
        print("TRASH-In database initialized!")
        print("===================================")
        print(f"Kiosk: {kiosk.kiosk_name}")
        print("\nRegistered waste categories:")

        for category in WasteCategory.query.order_by(
            WasteCategory.category_id
        ).all():
            print(
                f"- {category.category_name} "
                f"({category.valuation_method})"
            )

        print("\nNumber of compartments:", Bin.query.count())
        print("Database initialization complete!")


if __name__ == "__main__":
    initialize_database()
