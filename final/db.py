import sqlite3
from food import food_items  # Make sure each food item has 11 values now!

DATABASE_FILE = "UtanoDietician.db"

def init_food_data():
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()

    # Recreate the table to include portion_guide
    cursor.execute("DROP TABLE IF EXISTS foods")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            food_group TEXT,
            calories REAL,
            protein REAL,
            carbs REAL,
            fats REAL,
            folate REAL,
            iron REAL,
            is_vegetarian BOOLEAN,
            is_gluten_free BOOLEAN,
            portion_guide TEXT,
            meal_type TEXT
        )
    """)

    cursor.executemany("""
        INSERT INTO foods 
        (name, food_group, calories, protein, carbs, fats, folate, iron, is_vegetarian, is_gluten_free, portion_guide, meal_type) 
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, food_items)

    conn.commit()
    conn.close()
    print("✅ Food data with portion guide inserted from food.py.")

if __name__ == "__main__":
    init_food_data()

