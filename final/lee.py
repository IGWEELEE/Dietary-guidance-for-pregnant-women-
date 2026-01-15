import streamlit as st  # Main library for creating the web app interface
import sqlite3  # Database operations
from datetime import datetime, timedelta  # Handling dates and times
from typing import List, Dict  # Type hints for better code documentation
import pandas as pd  # Data manipulation and display
import re  # Regular expressions for input validation
from PIL import Image  # Image processing for logos
import os  # Accessing environment variables
import json  # Reading configuration files
from dotenv import load_dotenv  # Loading environment variables
from spyder.plugins.completion.providers.languageserver.decorators import send_notification
from statsmodels.tsa.base import prediction as statsmodels_prediction  # (Not currently used)

# ======================
# CONFIGURATION SETUP
# ======================
load_dotenv()  # Load environment variables from .env file

# Load application configurations from JSON files
with open("config.json") as f:
    config = json.load(f)  # Contains medical conditions, activity levels, password rules

with open("nutrition_config.json") as f:
    nutrition_config = json.load(f)  # Contains nutritional guidelines and adjustments

# Set configuration variables from environment and config files
DATABASE_FILE = os.getenv("DATABASE_FILE", "UtanoDietician.db")  # Database file path
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME")  # Admin credentials
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
MEDICAL_CONDITIONS = config["medical_conditions"]  # List of supported conditions
ACTIVITY_LEVELS = config["activity_levels"]  # List of activity levels
PASSWORD_RULES = config["password_rules"]  # Password complexity requirements


# ======================
# CORE FUNCTIONS
# ======================
# Validates whether a given password meets the defined password rules
def validate_password(password: str) -> bool:
    # Check if password length is less than minimum required
    if len(password) < PASSWORD_RULES["min_length"]:
        return False
    # Check if first character is uppercase when required
    if PASSWORD_RULES["require_uppercase"] and not password[0].isupper():
        return False
    # Check if there's at least one digit when required
    if PASSWORD_RULES["require_digit"] and not any(char.isdigit() for char in password):
        return False
    # All checks passed
    return True


# Validates whether an email address matches the correct pattern
def validate_email(email: str) -> bool:
    # Regular expression for standard email format
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


# Validates the username based on specific requirements
def validate_username(username: str) -> bool:
    """Validate username requirements:
    - Starts with capital letter
    - Alphanumeric characters only
    - Length between 4 and 20 characters
    """
    return (username
            and username[0].isupper()  # First letter must be uppercase
            and username.isalnum()  # Must contain only letters and numbers
            and 4 <= len(username) <= 20)  # Length between 4 and 20 characters


# Calculates Body Mass Index (BMI) from weight (kg) and height (cm)
def calculate_bmi(weight: float, height: float) -> float:
    height_in_meters = height / 100  # Convert height to meters
    return weight / (height_in_meters ** 2)


# Calculates Basal Metabolic Rate (BMR) using Mifflin-St Jeor equation
def calculate_bmr(weight, height, age):
    return (10 * weight) + (6.25 * height) - (5 * age) - 161

# Calculates Total Daily Energy Expenditure (TDEE) based on BMR, activity, and trimester
def calculate_tdee(bmr, activity_level, trimester):
    activity_factors = {
        'Sedentary': 1.2,
        'Lightly Active': 1.375,
        'Moderately Active': 1.55,
        'Very Active': 1.725
    }

    # Example hardcoded calorie adjustments (replace with your own config if needed)
    trimester_adjustments = [85, 285, 475]  # 1st, 2nd, 3rd trimester

    # Validate trimester
    if trimester not in [1, 2, 3]:
        raise ValueError("Trimester must be 1, 2, or 3")

    activity_factor = activity_factors.get(activity_level, 1.2)
    adjustment = trimester_adjustments[trimester - 1]

    return (bmr * activity_factor) + adjustment

# Calculates protein needs based on weight and trimester
def calculate_protein_needs(weight, trimester):
    base_protein = 0.8 * weight  # Base protein requirement (g/kg)
    adjustment = nutrition_config["trimester_adjustments"]["protein"][trimester - 1]
    return base_protein + adjustment


# Calculates micronutrient needs based on trimester and health condition
def calculate_micronutrient_needs(trimester: int, condition: str = None) -> dict:
    """
    Returns a dict of daily micronutrient targets (mg or µg) based on WHO antenatal guidelines,
    with optional adjustments for gestational diabetes or preeclampsia.
    """
    # 1. Load baseline (make sure JSON has iron=27 for pregnancy)
    needs = nutrition_config["baseline_nutrients"].copy()

    # 2. Validate trimester
    if trimester not in (1, 2, 3):
        raise ValueError("Trimester must be 1, 2, or 3")

    # 3. Trimester-specific overrides (if you didn't update JSON)
    #    – Folate remains 400 throughout
    #    – Iron set to 27 for all trimesters per WHO
    needs["iron"] = 27
    #    – If you want extra folate in later trimesters:
    if trimester >= 2:
        needs["folate"] = 600  # WHO often recommends 600 µg in 2nd/3rd

    # 4. Condition-based tweaks
    if condition == "Gestational Diabetes":
        needs["zinc"] = max(needs.get("zinc", 0), 15)
    elif condition == "Preeclampsia":
        needs["calcium"] = max(needs.get("calcium", 0), 1200)

    return needs


# ======================
# DATABASE OPERATIONS
# ======================
# Function to create necessary database tables
def create_tables():
    # Load default configuration from JSON file
    with open("config.json") as f:
        config = json.load(f)

    # Connect to SQLite database
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()

    # Create 'users' table if it doesn't already exist
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            email TEXT PRIMARY KEY,
            username TEXT UNIQUE,
            password TEXT,
            first_name TEXT,
            last_name TEXT,
            age INTEGER,
            pre_pregnancy_weight REAL,
            height REAL,
            trimester INTEGER,
            medical_conditions TEXT,
            activity_level TEXT
        )
    """)

    # Create 'success_stories' table if it doesn't exist
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS success_stories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT,
            username TEXT,
            story TEXT,
            submission_date TEXT,
            approved BOOLEAN DEFAULT 0,
            FOREIGN KEY (user_email) REFERENCES users(email)
        )
    """)
    # Note: folate is in µg, iron is in mg
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            food_group TEXT CHECK(food_group IN ('Grains', 'Proteins', 'Dairy', 'Fruits', 'Vegetables', 'Fats')),
            calories REAL,
            protein REAL,
            carbs REAL,
            fats REAL,
            folate REAL,
            iron REAL,
            is_vegetarian BOOLEAN,
            is_gluten_free BOOLEAN,
            portion_guide TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ratings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT,
            username TEXT,
            rating INTEGER CHECK(rating BETWEEN 1 AND 5),
            review TEXT,
            submission_date TEXT,
            FOREIGN KEY (user_email) REFERENCES users(email)
        )
    """)
    # Update any NULL ages in users table with default age from config
    cursor.execute("""
        UPDATE users 
        SET age = ? 
        WHERE age IS NULL
    """, (config['default_age'],))

    # Save changes and close connection
    conn.commit()
    conn.close()

def generate_effectiveness_report():
    conn = sqlite3.connect(DATABASE_FILE)
    # Compare predicted vs actual outcomes
    report = pd.read_sql("""
        SELECT u.trimester, AVG(h.value) as avg_glucose
        FROM health_metrics h
        JOIN users u ON h.user_email = u.email
        WHERE h.metric_type = 'glucose'
        GROUP BY u.trimester
    """, conn)
    conn.close()
    return report


def recommend_gd_meals(user_data, recent_glucose):
    conn = sqlite3.connect(DATABASE_FILE)

    # Dynamic carb limits based on glucose
    carb_limit = 30 if recent_glucose > 140 else 45

    query = f"""
        SELECT * FROM foods
        WHERE carbs <= {carb_limit}
        AND fiber >= 3  # Prioritize high-fiber
        ORDER BY RANDOM()
        LIMIT 3
    """
    meals = pd.read_sql(query, conn)
    conn.close()
    return meals


def check_notifications():
    conn = sqlite3.connect(DATABASE_FILE)

    # Get users who haven't logged today
    inactive_users = pd.read_sql("""
        SELECT email FROM users 
        WHERE email NOT IN (
            SELECT DISTINCT user_email FROM health_metrics
            WHERE date = DATE('now')
        )
    """, conn)

    # Send reminders (implementation varies by platform)
    for email in inactive_users['email']:
        send_notification(email, config["notifications"]["reminders"]["meal_logging"])

    conn.close()

def get_streak_days(email: str) -> int:
    """Calculate consecutive days of activity (logging meals/metrics)"""
    try:
        conn = sqlite3.connect(DATABASE_FILE)
        cursor = conn.cursor()

        # Get dates with activity (either meals or metrics logged)
        cursor.execute("""
            SELECT DISTINCT date FROM (
                SELECT submission_date as date FROM success_stories WHERE user_email = ?
                UNION
                SELECT date FROM health_metrics WHERE user_email = ?
            ) 
            ORDER BY date DESC
        """, (email, email))

        dates = [datetime.strptime(row[0], "%Y-%m-%d").date() for row in cursor.fetchall()]
        streak = 0

        # Calculate consecutive day streak
        today = datetime.now().date()
        for i in range(len(dates)):
            if dates[i] == today - timedelta(days=i):
                streak += 1
            else:
                break

        return streak
    except Exception as e:
        st.error(f"Error calculating streak: {e}")
        return 0
    finally:
        if conn:
            conn.close()

def submit_rating(email: str, username: str, rating: int, review: str = "") -> bool:
    """Submit a user rating to the database"""
    try:
        conn = sqlite3.connect(DATABASE_FILE)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO ratings (user_email, username, rating, review, submission_date)
            VALUES (?, ?, ?, ?, ?)
        """, (email, username, rating, review, datetime.now().strftime("%Y-%m-%d")))
        conn.commit()
        return True
    except Exception as e:
        st.error(f"Error submitting rating: {e}")
        return False
    finally:
        if conn:
            conn.close()

def get_average_rating() -> float:
    """Calculate the average rating from all submissions"""
    try:
        conn = sqlite3.connect(DATABASE_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT AVG(rating) FROM ratings")
        result = cursor.fetchone()[0]
        return float(result) if result else 0.0
    except Exception as e:
        st.error(f"Error calculating average rating: {e}")
        return 0.0
    finally:
        if conn:
            conn.close()

def get_recent_reviews(limit: int = 3) -> List[Dict]:
    """Get most recent reviews with ratings"""
    try:
        conn = sqlite3.connect(DATABASE_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT username, rating, review, submission_date 
            FROM ratings 
            WHERE review IS NOT NULL AND review != ''
            ORDER BY submission_date DESC
            LIMIT ?
        """, (limit,))
        return cursor.fetchall()
    except Exception as e:
        st.error(f"Error fetching reviews: {e}")
        return []
    finally:
        if conn:
            conn.close()

# Function to insert a new user into the 'users' table
def insert_user(email, username, password):
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO users (email, username, password)
        VALUES (?, ?, ?)
    """, (email, username, password))
    conn.commit()
    conn.close()

# Retrieve user record by email
def get_user_by_email(email):
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE email=?", (email,))
    user = cursor.fetchone()
    conn.close()
    return user

# Retrieve user record by username
def get_user_by_username(username):
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username=?", (username,))
    user = cursor.fetchone()
    conn.close()
    return user

# Update the user's profile information in the database
def update_user_profile(email, first_name, last_name, age, weight, height, trimester, conditions, activity):
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    try:
        # Convert list of conditions to string format if needed
        conditions_str = conditions if isinstance(conditions, str) else ', '.join(conditions)

        # Ensure numeric values are correctly converted
        age = int(age)
        weight = float(weight)
        height = float(height)
        trimester = int(trimester)

        # Execute update query
        cursor.execute("""
            UPDATE users
            SET first_name=?, last_name=?, age=?, pre_pregnancy_weight=?, height=?,
                trimester=?, medical_conditions=?, activity_level=?
            WHERE email=?
        """, (
            str(first_name),
            str(last_name),
            age,
            weight,
            height,
            trimester,
            str(conditions_str),
            str(activity),
            str(email)
        ))

        # Commit changes
        conn.commit()
    except Exception as e:
        # Handle errors (possibly using Streamlit if integrated with UI)
        st.error(f"Database update error: {str(e)}")
        raise e
    finally:
        # Ensure connection is closed even if an error occurs
        conn.close()


# ======================
# STREAMLIT UI
# ======================

create_tables()  # Create necessary database tables on app start

# Initialize session state variables to track user login and info
if 'logged_in' not in st.session_state:
    st.session_state.logged_in = False
if 'admin_logged_in' not in st.session_state:
    st.session_state.admin_logged_in = False
if 'email' not in st.session_state:
    st.session_state.email = None
if 'username' not in st.session_state:
    st.session_state.username = None

# Configure Streamlit page settings
st.set_page_config(
    page_title="Utano Dietician",  # Page title
    page_icon="🍎",                # Tab icon
    layout="wide",                 # Full-width layout
    initial_sidebar_state="expanded"  # Sidebar shown by default
)

# Sidebar title and branding image
st.sidebar.title("Utano Dietician")
st.markdown("<style>h1 {color: #4CAF50;}</style>", unsafe_allow_html=True)
try:
    img = Image.open("images/utano.png").resize((200, 100))
    st.sidebar.image(img)
except FileNotFoundError:
    st.sidebar.warning("Logo image not found")
except Exception as e:
    st.sidebar.error(f"Error loading image: {str(e)}")

# Display current date and time in sidebar
now = datetime.now()
st.sidebar.markdown(f"<h3 style='color: red;'>Current Date:</h3>", unsafe_allow_html=True)
st.sidebar.markdown(f"<h3 style='color: #4CAF50;'>{now.strftime('%Y-%m-%d')}</h3>", unsafe_allow_html=True)
st.sidebar.markdown(f"<h3 style='color: red;'>Current Time:</h3>", unsafe_allow_html=True)
st.sidebar.markdown(f"<h3 style='color: #4CAF50;'>{now.strftime('%H:%M:%S')}</h3>", unsafe_allow_html=True)

# Sidebar menu options based on login state
if st.session_state['logged_in']:
    menu = ["Home", "View Profile", "Update Profile", "Rate Us", "Share Your Story", "Logout"]
elif st.session_state['admin_logged_in']:
    menu = ["Admin", "Logout"]
else:
    menu = ["Home", "Login", "Sign Up", "Admin"]

# Dropdown menu for user navigation
choice = st.sidebar.selectbox("Select an option", menu)

# ======================
# PAGE ROUTING
# ======================

def recommend_meals(user_data: dict, num_meals: int = 3):
    conn = sqlite3.connect(DATABASE_FILE)
    meals_df = pd.read_sql("SELECT * FROM foods", conn)
    conn.close()

    # Shuffle to simulate randomness
    meals_df = meals_df.sample(frac=1).reset_index(drop=True)

    meal_list = []
    items_per_meal = 3  # you can tweak this

    for i in range(num_meals):
        meal_items = meals_df.iloc[i * items_per_meal : (i + 1) * items_per_meal]

        total_calories = meal_items["calories"].sum()
        total_protein = meal_items["protein"].sum()
        total_carbs = meal_items["carbs"].sum()
        total_fats = meal_items["fats"].sum()

        meal_list.append({
            "meal_type": ["Breakfast", "Lunch", "Dinner"][i],
            "foods": meal_items.to_dict('records'),
            "calories": total_calories,
            "protein": total_protein,
            "carbs": total_carbs,
            "fats": total_fats,
        })

    return meal_list


# Retrieve all approved success stories from database
def get_approved_success_stories() -> List[Dict]:
    try:
        conn = sqlite3.connect(DATABASE_FILE)
        conn.row_factory = sqlite3.Row  # Enable dict-like access to rows
        cursor = conn.cursor()
        cursor.execute("""
            SELECT username, story, submission_date 
            FROM success_stories 
            WHERE approved = 1
            ORDER BY submission_date DESC
        """)
        return cursor.fetchall()
    except Exception as e:
        st.error(f"Error fetching stories: {e}")
        return []
    finally:
        if conn:
            conn.close()

# Insert new success story into the database
def submit_success_story(email: str, username: str, story: str) -> bool:
    try:
        conn = sqlite3.connect(DATABASE_FILE)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO success_stories (user_email, username, story, submission_date)
            VALUES (?, ?, ?, ?)
        """, (email, username, story, datetime.now().strftime("%Y-%m-%d")))
        conn.commit()
        return True
    except Exception as e:
        st.error(f"Error submitting story: {e}")
        return False
    finally:
        if conn:
            conn.close()

# Update user's profile information
def update_user_profile(email, first_name, last_name, age, pre_pregnancy_weight, height, trimester, medical_conditions, activity_level):
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE users
            SET first_name=?, last_name=?, age=?, pre_pregnancy_weight=?, height=?,
                trimester=?, medical_conditions=?, activity_level=?
            WHERE email=?
        """, (
            first_name,
            last_name,
            int(age),
            float(pre_pregnancy_weight),
            float(height),
            int(trimester),
            medical_conditions,
            activity_level,
            email
        ))
        conn.commit()
    except Exception as e:
        st.error(f"Database update error: {str(e)}")
        raise e
    finally:
        conn.close()

# Core prediction logic for fetal outcome and dietary needs
def predict_fetal_outcome_and_diet(user_data: Dict) -> Dict:
    # Extract required user data
    age = user_data["Age"]
    weight = user_data["Weight"]
    height = user_data["Height"]
    bmi = user_data["BMI"]
    trimester = user_data["Trimester"]
    medical_conditions = user_data["Medical Conditions"].split(',') if user_data["Medical Conditions"] else []
    activity_level = user_data["Activity Level"]

    # Calculate nutritional parameters
    bmr = calculate_bmr(weight, height, age)
    tdee = calculate_tdee(bmr, activity_level, trimester)
    protein = calculate_protein_needs(weight, trimester)
    micronutrients = calculate_micronutrient_needs(trimester, medical_conditions[0] if medical_conditions else None)

    # Set default outcomes and notes
    fetal_outcome = "Normal"
    child_health = "Healthy"
    diet_components = []
    additional_notes = []

    # Adjust outcomes based on BMI
    if bmi < 18.5:
        fetal_outcome = "Potential for Low Birth Weight"
        child_health = "Monitor for developmental delays"
        tdee += 300
        diet_components.append("High-Calorie")
    elif bmi >= 30:
        fetal_outcome = "Potential for High Birth Weight"
        child_health = "Monitor for birth complications"
        diet_components.append("Calorie-Controlled")

    # Adjustments for gestational diabetes
    if "Gestational Diabetes" in medical_conditions:
        fetal_outcome = "Gestational Diabetes Management Needed"
        child_health = "Monitor for macrosomia or neonatal hypoglycemia"
        diet_components.append("Low-Glycemic")
        additional_notes.append("Monitor carbohydrate intake")

    # Adjustments for preeclampsia
    if "Preeclampsia" in medical_conditions:
        fetal_outcome = "Preeclampsia Management Needed"
        child_health = "Monitor for preterm birth or low birth weight"
        diet_components.append("Low-Sodium")
        additional_notes.append("Increase protein intake")

    # Trimester-specific recommendations
    if trimester == 2:
        diet_components.append("High-Protein")
        additional_notes.append(f"Increase protein to {protein:.0f}g daily")
    elif trimester == 3:
        diet_components.append("High-Fiber")
        additional_notes.append("Increase fiber to prevent constipation")

    # Determine overall recommended diet
    recommended_diet = " ".join(diet_components) + " Diet" if diet_components else "Balanced Diet"

    # Append nutritional information to recommendations
    additional_notes.append(f"Caloric needs: {tdee:.0f} kcal/day")
    additional_notes.append(f"Protein: {protein:.0f}g/day")
    additional_notes.extend([f"{k.capitalize()}: {v}mg/day" for k, v in micronutrients.items()])

    if additional_notes:
        recommended_diet += " with:\n- " + "\n- ".join(additional_notes)

    # Return final recommendations
    return {
        "Fetal_Outcome": fetal_outcome,
        "Child_Health": child_health,
        "Recommended_Diet": recommended_diet,
        "Nutritional_Needs": {
            "Calories": tdee,
            "Protein": protein,
            **micronutrients
        }
    }

# Delete a user account by email
def delete_user(email):
    try:
        conn = sqlite3.connect(DATABASE_FILE)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE email=?", (email,))
        conn.commit()
        return True
    except Exception as e:
        st.error(f"Error deleting user: {e}")
        return False
    finally:
        if conn:
            conn.close()

# Update user credentials (username and/or password)
def update_user(email, username=None, password=None):
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    if username and password:
        cursor.execute("UPDATE users SET username=?, password=? WHERE email=?", (username, password, email))
    elif username:
        cursor.execute("UPDATE users SET username=? WHERE email=?", (username, email))
    elif password:
        cursor.execute("UPDATE users SET password=? WHERE email=?", (password, email))
    conn.commit()
    conn.close()

# HOME PAGE
if choice == "Home":
    st.title("Welcome to Utano Dietician")
    st.markdown("<style>h1 {color: #4CAF50;}</style>", unsafe_allow_html=True)

    img = Image.open("images/pregnancy_nutrition.png")
    img = img.resize((300, 200))
    st.image(img)

    # Add rating display at the top
    avg_rating = get_average_rating()
    if avg_rating > 0:
        st.subheader(f"⭐ Average Rating: {avg_rating:.1f}/5")

        # Show star visualization
        full_stars = int(avg_rating)
        half_star = 1 if (avg_rating - full_stars) >= 0.5 else 0
        empty_stars = 5 - full_stars - half_star

        stars = "★" * full_stars + "½" * half_star + "☆" * empty_stars
        st.markdown(f"<h3 style='color: gold;'>{stars}</h3>", unsafe_allow_html=True)

        # Show recent reviews
        reviews = get_recent_reviews()
        if reviews:
            with st.expander("See what others are saying", expanded=False):
                for review in reviews:
                    st.markdown(f"""
                        **{review['username']}** ({review['rating']}★)  
                        *"{review['review']}"*  
                        <small>{review['submission_date']}</small>
                        ---
                    """, unsafe_allow_html=True)

    # If user is logged in, greet with personalized message
    if st.session_state['logged_in']:
        st.markdown(f"""
            ### Welcome back, {st.session_state['username']}!

            You can now:
            - View your profile and recommendations
            - Update your profile information
            - Get personalized diet advice
            - Rate Us
            - Share Your Success Story After using the system

            Use the sidebar to navigate to the different sections.
        """)
    else:
        # For visitors not logged in, show general platform description
        st.markdown("""
            ### Your Personalized Pregnancy Nutrition Guide

            Utano Dietician provides customized nutrition recommendations based on your:
            - Pregnancy trimester
            - Health profile
            - Medical conditions
            - Activity level

            Get started by creating an account or logging in!
        """)

        # Show expandable section for success stories
        with st.expander("Success Stories", expanded=True):
            stories = get_approved_success_stories()  # Fetch approved stories

            if stories:
                cols = st.columns(3)  # Layout: 3 columns for top stories
                for idx, story in enumerate(stories[:3]):  # Show up to 3 stories
                    with cols[idx % 3]:
                        st.markdown(f"""
                            **{story['username']}**  
                            *"{story['story']}"*  
                            <small>{story['submission_date']}</small>
                        """, unsafe_allow_html=True)

                # Show all stories if there are more than 3
                if len(stories) > 3:
                    if st.button("View More Success Stories"):
                        st.write("### All Success Stories")
                        for story in stories:
                            st.markdown(f"""
                                **{story['username']}** ({story['submission_date']})  
                                *"{story['story']}"*  
                                ---
                            """)
            else:
                st.info("No success stories yet. Be the first to share your experience!")  # If none exist

elif choice == "Rate Us":
    if not st.session_state.get('logged_in'):
        st.warning("⚠️ Please login first to rate our service")
    else:
        st.subheader("Rate Your Experience")

        with st.form("rating_form"):
            rating = st.slider("Your rating", 1, 5, 5)
            review = st.text_area("Optional review (what did you like?)", max_chars=200)

            if st.form_submit_button("Submit Rating"):
                if submit_rating(
                        st.session_state['email'],
                        st.session_state['username'],
                        rating,
                        review
                ):
                    st.success("✅ Thank you for your feedback!")
                    st.balloons()
                else:
                    st.error("❌ Failed to submit rating. Please try again.")

# SIGN-UP PAGE
elif choice == "Sign Up":
    st.subheader("Create an Account")  # Display sign-up form title

    # Input fields for sign-up
    email = st.text_input("Email")
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    re_enter_password = st.text_input("Re-enter Password", type="password")

    if st.button("Create Account"):
        errors = []  # List to collect validation errors

        # Validation checks
        if not email or not validate_email(email):
            errors.append("❌ Please enter a valid email address")

        if not username or not validate_username(username):
            errors.append("❌ Username must start with capital letter, 4-20 alphanumeric characters")

        if not password or not validate_password(password):
            errors.append("❌ Password must be at least 8 characters, first capital letter and one number")

        if password != re_enter_password:
            errors.append("❌ Passwords do not match")

        if get_user_by_email(email):
            errors.append("❌ Email already registered")

        if get_user_by_username(username):
            errors.append("❌ Username already taken")

        # Display validation errors if any
        if errors:
            for error in errors:
                st.error(error)
        else:
            insert_user(email, username, password)  # Store new user in DB
            st.success("✅ Account created successfully! Please login.")
            st.balloons()  # Fun animation
            st.rerun()  # Refresh the app to return to login state

# LOGIN PAGE
elif choice == "Login":
    st.subheader("Login")  # Display login section title

    # Input fields for login
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    # If user is already logged in, allow them to submit a success story
    if st.session_state.get('logged_in'):
        with st.form("success_story_form"):
            st.write("### Share Your Success Story")
            user_story = st.text_area(
                "Your experience with Utano Dietician",
                placeholder="How has our system helped you?",
                max_chars=500
            )

            if st.form_submit_button("Submit Story"):
                if user_story.strip():  # Check if story is not empty
                    if submit_success_story(
                        st.session_state['email'],
                        st.session_state['username'],
                        user_story
                    ):
                        st.success("✅ Thank you for sharing your story! It will be reviewed before publishing.")
                        st.balloons()
                    else:
                        st.error("❌ Failed to submit story. Please try again.")
                else:
                    st.warning("⚠️ Please write your story before submitting")

    # Login form submit logic
    if st.button("Login"):
        st.balloons()
        user = get_user_by_username(username)  # Fetch user data from DB

        # Authenticate credentials (basic match - ideally use hashed passwords!)
        if user and user[2] == password:
            st.session_state['logged_in'] = True  # Set session login flag
            st.session_state['email'] = user[0]  # Store email in session
            st.session_state['username'] = user[1]  # Store username in session
            st.success("✅ Logged in successfully!")
            st.rerun()  # Refresh app state
        else:
            st.error("❌ Invalid username or password")  # Invalid login message

# View Profile Logic
# Main Profile Update Logic
elif choice == "View Profile":
    if not st.session_state['logged_in']:

        st.warning("⚠️ Please login first")
    else:
        email = st.session_state['email']
        user = get_user_by_email(email)

        if not user:
            st.error("❌ User not found")

        # Check if profile is complete (has at least basic info)
        profile_complete = all([
            user[3],  # first_name
            user[4],  # last_name
            user[5] is not None,  # age
            user[6] is not None,  # weight
            user[7] is not None   # height
        ])
        if not profile_complete:
            st.subheader("Complete Your Profile")
            st.info("To receive personalized recommendations, please complete your profile. Use the sidebar to navigate and select 'Update Profile' to fill out the form.")

            st.stop()  # Safely halt further execution

        try:
            # Map trimester and activity level to user-friendly labels
            trimester_labels = {
                1: "First Trimester (0–13 weeks)",
                2: "Second Trimester (14–27 weeks)",
                3: "Third Trimester (28–40 weeks)"
            }

            activity_labels = {
                "Low": "Low (mostly sitting or lying down)",
                "Moderate": "Moderate (light walking, chores)",
                "High": "High (regular exercise, active job)"
            }

            # Calculate BMI
            bmi = calculate_bmi(user[6], user[7])
            weight_status = "Underweight" if bmi < 18.5 else "Normal" if bmi < 24.9 else "Overweight" if bmi < 29.9 else "Obese"

            # Create tabs
            tab1, tab2 = st.tabs(["Profile Overview", "Meal Planner"])

            with tab1:
                st.subheader("Your Profile Data:")
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**First Name:** {user[3]}")
                    st.write(f"**Last Name:** {user[4]}")
                    st.write(f"**Age:** {user[5]}")
                    st.write(f"**Username:** {user[1]}")
                with col2:
                    st.write(f"**Pre-Pregnancy Weight:** {user[6]} kg")
                    st.write(f"**Height:** {user[7]} cm")
                    st.write(f"**Which stage of pregnancy are you in?:** {trimester_labels.get(user[8], 'Unknown')}")
                    st.write(f"**Daily Movement:** {activity_labels.get(user[10], 'Unknown')}")

                st.write(f"**Medical Conditions:** {user[9] if user[9] else 'None'}")
                st.write(f"**BMI:** {bmi:.2f} ({weight_status})")

                # Generate dietary recommendations
                prediction_result = predict_fetal_outcome_and_diet({
                    "Age": user[5],
                    "Weight": user[6],
                    "Height": user[7],
                    "BMI": bmi,
                    "Trimester": user[8],
                    "Medical Conditions": user[9],
                    "Activity Level": user[10]
                })

                st.subheader("Your Recommendations:")
                st.write(f"**Fetal Outcome:** {prediction_result['Fetal_Outcome']}")
                st.write(f"**Child Health:** {prediction_result['Child_Health']}")
                st.write("**Recommended Diet:**")
                st.markdown(prediction_result['Recommended_Diet'].replace('\n', '  \n'))

            with tab2:
                st.subheader("Your Personalized Meal Plan")
                user_data = {
                    "weight": user[6],
                    "trimester": user[8],
                    "bmr": calculate_bmr(user[6], user[7], user[5]),
                    "activity_level": user[10]
                }

                try:
                    meals = recommend_meals(user_data)

                    if meals:
                        for meal in meals:
                            st.subheader(f"🍽️ {meal['meal_type']}")

                            for food in meal["foods"]:
                                st.markdown(f"**• {food['name']}**  \n"
                                            f"Portion: {food['portion_guide']}  \n"
                                            f"Food Group: {food['food_group']}")

                            st.markdown(f"**Total Calories:** {meal['calories']} kcal")
                            st.markdown(f"**Protein:** {meal['protein']}g")
                            st.markdown(f"**Carbs:** {meal['carbs']}g")
                            st.markdown(f"**Fats:** {meal['fats']}g")

                            nutrition_cols = st.columns(3)
                            with nutrition_cols[0]:
                                st.metric("Protein", f"{meal['protein']}g")
                            with nutrition_cols[1]:
                                st.metric("Carbs", f"{meal['carbs']}g")
                            with nutrition_cols[2]:
                                st.metric("Fats", f"{meal['fats']}g")

                            st.markdown("---")
                    else:
                        st.warning("No suitable meals found. Please check your food database.")
                except Exception as e:
                    st.error(f"Error generating meal plan: {str(e)}")

        except Exception as e:
            st.error(f"Error displaying profile: {str(e)}")

elif choice == "Update Profile":
    if not st.session_state.get('logged_in'):
        st.warning("⚠️ Please login first")
    else:
        email = st.session_state['email']
        user = get_user_by_email(email)

        if not user:
            st.error("❌ User not found")
        else:
            st.subheader("Update Your Profile")

            # Mapping for trimester and activity level
            trimester_options = [
                "First Trimester (0–13 weeks)",
                "Second Trimester (14–27 weeks)",
                "Third Trimester (28–40 weeks)"
            ]
            activity_options = [
                "Low (mostly sitting or lying down)",
                "Moderate (light walking, chores)",
                "High (regular exercise, active job)"
            ]

            # Reverse maps to store in database
            trimester_map = {
                "First Trimester (0–13 weeks)": 1,
                "Second Trimester (14–27 weeks)": 2,
                "Third Trimester (28–40 weeks)": 3
            }
            activity_map = {
                "Low (mostly sitting or lying down)": "Low",
                "Moderate (light walking, chores)": "Moderate",
                "High (regular exercise, active job)": "High"
            }

            # Load current user data
            current_values = {
                "username": user[1] or "",
                "first_name": user[3] or "",
                "last_name": user[4] or "",
                "age": user[5] if user[5] is not None else 25,
                "weight": user[6] if user[6] is not None else 60.0,
                "height": user[7] if user[7] is not None else 160.0,
                "Which stage of pregnancy are you in?": trimester_options[user[8] - 1] if user[8] else trimester_options[0],
                "conditions": user[9].split(',') if user[9] else ["None"],
                "Daily Movement": next((k for k, v in activity_map.items() if v == user[10]), activity_options[1])
            }

            # Form UI
            with st.form("update_profile_form", clear_on_submit=False):
                st.markdown("### Account Information")
                new_username = st.text_input("Username", value=current_values["username"])
                new_password = st.text_input("New Password (leave blank to keep current)", type="password")
                confirm_pass = st.text_input("Confirm Password", type="password")

                st.markdown("### Personal Information")
                col1, col2 = st.columns(2)
                with col1:
                    new_first_name = st.text_input("First Name*", value=current_values["first_name"])
                with col2:
                    new_last_name = st.text_input("Last Name*", value=current_values["last_name"])

                new_age = st.number_input("Age*", min_value=18, max_value=60, value=current_values["age"])

                st.markdown("### Health Information")
                col1, col2 = st.columns(2)
                with col1:
                    new_weight = st.number_input("Weight (kg)*", min_value=40.0, max_value=200.0,
                                                 value=current_values["weight"], step=0.1)
                with col2:
                    new_height = st.number_input("Height (cm)*", min_value=140.0, max_value=220.0,
                                                 value=current_values["height"], step=0.1)

                new_trimester_label = st.selectbox("Which stage of pregnancy are you in?*", trimester_options, index=trimester_options.index(current_values["Which stage of pregnancy are you in?"]))
                new_condition = st.selectbox("Medical Condition*", ["None", "Gestational Diabetes", "Preeclampsia"],
                                             index=0 if current_values["conditions"][0] == "None" else 1)

                new_activity_label = st.selectbox("Daily Movement*", activity_options, index=activity_options.index(current_values["Daily Movement"]))

                st.markdown("**Required fields*")

                if st.form_submit_button("Update Profile"):
                    errors = []

                    # Validate required fields
                    if not new_first_name.strip():
                        errors.append("❌ First name is required")
                    if not new_last_name.strip():
                        errors.append("❌ Last name is required")
                    if not new_weight:
                        errors.append("❌ Weight is required")
                    if not new_height:
                        errors.append("❌ Height is required")

                    # Validate password if provided
                    if new_password:
                        if new_password != confirm_pass:
                            errors.append("❌ Passwords do not match")
                        elif not validate_password(new_password):
                            errors.append("❌ Password must be at least 8 characters, start with a capital letter, and contain a number")

                    # Validate username
                    if new_username != current_values["username"]:
                        if not validate_username(new_username):
                            errors.append("❌ Username must start with a capital letter and be 4–20 alphanumeric characters")
                        elif get_user_by_username(new_username):
                            errors.append("❌ Username already taken")

                    # In update profile section:
                    valid_conditions = ["None", "Gestational Diabetes", "Preeclampsia"]
                    if new_condition not in valid_conditions:
                        errors.append("❌ Invalid medical condition selected")

                    if errors:
                        for error in errors:
                            st.error(error)
                    else:
                        try:
                            # Update username/password if changed
                            if new_username != current_values["username"] or new_password:
                                update_user(email, username=new_username,
                                            password=new_password if new_password else None)

                            # Store the mapped values
                            trimester_value = trimester_map[new_trimester_label]
                            activity_value = activity_map[new_activity_label]

                            update_user_profile(
                                email=email,
                                first_name=new_first_name,
                                last_name=new_last_name,
                                age=int(new_age),
                                pre_pregnancy_weight=float(new_weight),
                                height=float(new_height),
                                trimester=trimester_value,
                                medical_conditions=new_condition,
                                activity_level=activity_value
                            )
                            st.success("✅ Profile updated successfully!")
                            st.balloons()
                            st.rerun()
                        except Exception as e:
                            st.error(f"❌ Database error: {str(e)}")

# New section in the menu for users to share their experience
elif choice == "Share Your Story":
    # Ensure only logged-in users can submit stories
    if not st.session_state['logged_in']:
        st.warning("⚠️ Please login first to share your story")
    else:
        st.subheader("Share Your Success Story")
        st.write("Tell us how Utano Dietician has helped you!")

        # Story submission form
        with st.form("story_form", clear_on_submit=True):
            # Text area with a 500-character limit
            story = st.text_area("Your experience:",
                                 placeholder="Share your story... (max 500 characters)",
                                 max_chars=500)

            # Submit button for the form
            submitted = st.form_submit_button("Submit Story")

            # Form processing logic
            if submitted:
                if len(story.strip()) < 20:  # Ensure meaningful content
                    st.error("❌Please share more details (at least 20 characters)")
                elif story.strip():  # Proceed if story is valid
                    # Save the story using helper function (likely inserts into DB)
                    if submit_success_story(
                            st.session_state['email'],
                            st.session_state['username'],
                            story.strip()
                    ):
                        # Show success feedback
                        st.success("""
                            Thank you for sharing your story! 
                            Our team will review it before publishing.
                        """)
                        st.balloons()  # Add celebratory animation
                    else:
                        st.error("❌ Failed to submit your story. Please try again.")

elif choice == "Admin":
    # Check if admin is logged in
    if st.session_state.get('admin_logged_in'):
        st.subheader("Admin Dashboard")
        conn = sqlite3.connect(DATABASE_FILE)

        try:
            # Load all users from the database
            users_df = pd.read_sql("SELECT * FROM users", conn)

            if not users_df.empty:
                # Display user table, hide passwords
                st.dataframe(users_df.drop('password', axis=1, errors='ignore'))

                # Admin can input email to delete a user
                del_email = st.text_input("Enter the email of the user to delete")
                confirm_delete = st.checkbox("I confirm I want to delete this user")

                if st.button("Delete User"):
                    # Validation before deletion
                    if not del_email:
                        st.error("❌ Please enter an email address")
                    elif not confirm_delete:
                        st.error("❌ Please confirm deletion by checking the box")
                    elif del_email not in users_df['email'].values:
                        st.error("❌ No user found with that email address")
                    else:
                        # Call backend deletion function
                        if delete_user(del_email):
                            st.success("✅ User deleted successfully")
                            st.rerun()  # Refresh page
                        else:
                            st.error("❌ Failed to delete user")

                # Admin can moderate pending success stories
                with st.expander("📝 Success Stories Moderation"):
                    stories_df = pd.read_sql("""
                        SELECT id, username, story, submission_date 
                        FROM success_stories 
                        WHERE approved = 0
                        ORDER BY submission_date
                    """, conn)

                    if not stories_df.empty:
                        st.write("### Pending Stories for Approval")
                        for _, story in stories_df.iterrows():
                            with st.container():
                                # Show story with username and submission time
                                st.markdown(f"""
                                    **{story['username']}** ({story['submission_date']})  
                                    *"{story['story']}"*
                                """)

                                # Approve or reject buttons per story
                                col1, col2 = st.columns(2)
                                with col1:
                                    if st.button(f"✅ Approve", key=f"approve_{story['id']}"):
                                        # Mark story as approved
                                        conn.execute("""
                                            UPDATE success_stories 
                                            SET approved = 1 
                                            WHERE id = ?
                                        """, (story['id'],))
                                        conn.commit()
                                        st.success("✅ Story approved!")
                                        st.rerun()
                                with col2:
                                    if st.button(f"❌ Reject", key=f"reject_{story['id']}"):
                                        # Delete rejected story
                                        conn.execute("""
                                            DELETE FROM success_stories 
                                            WHERE id = ?
                                        """, (story['id'],))
                                        conn.commit()
                                        st.warning("⚠️ Story rejected")
                                        st.rerun()
                                st.write("---")
                    else:
                        st.info("No stories pending approval")
            else:
                st.warning("No users found in the database")

        except Exception as e:
            st.error(f"Database error: {str(e)}")
        finally:
            conn.close()

        # Admin logout button
        if st.button("Logout Admin"):
            st.session_state['admin_logged_in'] = False
            st.success("✅ Admin logged out")
            st.rerun()
    else:
        # Admin login fields
        admin_user = st.text_input("Admin Username")
        admin_pass = st.text_input("Admin Password", type="password")

        if st.button("Admin Login"):
            # Basic credential check (hardcoded or pre-configured)
            if admin_user == ADMIN_USERNAME and admin_pass == ADMIN_PASSWORD:
                st.session_state['admin_logged_in'] = True
                st.success("✅ Admin access granted")
                st.rerun()
            else:
                st.error("❌ Invalid admin credentials")

elif choice == "Logout":
    # If user is logged in
    if st.session_state['logged_in']:
        st.session_state['logged_in'] = False
        st.session_state['email'] = None
        st.session_state['username'] = None
        st.success("✅ Logged out successfully!")
        st.rerun()
    # If admin is logged in
    elif st.session_state['admin_logged_in']:
        st.session_state['admin_logged_in'] = False
        st.session_state['admin_login_time'] = None
        st.success("✅ Admin logged out")
        st.rerun()

if __name__ == "__main__":
    pass  # Required for some environments; script runs from main

