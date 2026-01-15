# ===========================
# IMPORT REQUIRED LIBRARIES
# ===========================
import streamlit as st  # For building the web application interface
import sqlite3  # For database operations
from datetime import datetime, timedelta  # For handling dates and times
from typing import List, Dict  # For type hints
import pandas as pd  # For data manipulation
import re  # For regular expressions (input validation)
from PIL import Image  # For image processing
import os  # For file system operations
import json  # For working with JSON configuration files
from dotenv import load_dotenv  # For loading environment variables
import joblib  # For loading machine learning models


# ===========================
# LOAD CONFIGURATIONS & MODELS
# ===========================
# Load the trained Random Forest model for fetal outcome prediction
# Load the feature list used by the model
rf_model = joblib.load("random_forest_model.pkl")
model_features = joblib.load("rf_model_features.pkl")
le = joblib.load("label_encoder.pkl")


# ===========================
# APPLICATION CONFIGURATION
# ===========================
load_dotenv()  # Load environment variables from .env file

# Load general application configurations
with open("config.json") as f:
    config = json.load(f)

# Load nutrition-specific configurations
with open("nutrition_config.json") as f:
    nutrition_config = json.load(f)

# Set configuration variables from environment or use defaults
DATABASE_FILE = os.getenv("DATABASE_FILE", "UtanoDietician.db")  # SQLite database file
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME")  # Admin login username
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")  # Admin login password
MEDICAL_CONDITIONS = config["medical_conditions"]  # Supported medical conditions
ACTIVITY_LEVELS = config["activity_levels"]  # Activity level options
PASSWORD_RULES = config["password_rules"]  # Password complexity requirements

# ===========================
# CORE UTILITY FUNCTIONS
# ===========================
def validate_password(password: str) -> bool:
    """Validate password against complexity rules"""
    if len(password) < PASSWORD_RULES["min_length"]:
        return False
    if PASSWORD_RULES["require_uppercase"] and not password[0].isupper():
        return False
    if PASSWORD_RULES["require_digit"] and not any(char.isdigit() for char in password):
        return False
    return True

def validate_email(email: str) -> bool:
    """Validate email format using regex"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def validate_username(username: str) -> bool:
    """Validate username format"""
    return (username
            and username[0].isupper()
            and username.isalnum()
            and 4 <= len(username) <= 20)

# ===========================
# DATABASE OPERATIONS
# ===========================
def create_tables():
    """Initialize database tables if they don't exist"""
    with open("config.json") as f:
        config = json.load(f)

    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()

    # Create users table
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

    # Create success stories table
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

    # Create foods table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            food_group TEXT CHECK(food_group IN ('Grains', 'Proteins', 'Dairy', 'Fruits', 'Vegetables', 'Fats', 'meal_type')),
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

    # Create ratings table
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

    # Set default age for any existing NULL values
    cursor.execute("""
        UPDATE users 
        SET age = ? 
        WHERE age IS NULL
    """, (config['default_age'],))

    conn.commit()
    conn.close()

def insert_user(email, username, password):
    """Insert a new user into the database"""
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO users (email, username, password)
        VALUES (?, ?, ?)
    """, (email, username, password))
    conn.commit()
    conn.close()

def get_user_by_email(email):
    """Retrieve user by email"""
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE email=?", (email,))
    user = cursor.fetchone()
    conn.close()
    return user

def get_user_by_username(username):
    """Retrieve user by username"""
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username=?", (username,))
    user = cursor.fetchone()
    conn.close()
    return user

def update_user_profile(email, first_name, last_name, age, pre_pregnancy_weight, height, trimester, medical_conditions, activity_level):
    """Update user profile information"""
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    try:
        # Convert list to string if necessary
        conditions_str = medical_conditions if isinstance(medical_conditions, str) else ', '.join(medical_conditions)

        cursor.execute("""
            UPDATE users
            SET first_name=?, last_name=?, age=?, pre_pregnancy_weight=?, height=?,
                trimester=?, medical_conditions=?, activity_level=?
            WHERE email=?
        """, (
            str(first_name),
            str(last_name),
            int(age),
            float(pre_pregnancy_weight),
            float(height),
            int(trimester),
            str(conditions_str),
            str(activity_level),
            str(email)
        ))
        conn.commit()
    except Exception as e:
        st.error(f"Database update error: {str(e)}")
        raise e
    finally:
        conn.close()

def submit_success_story(email: str, username: str, story: str) -> bool:
    """Submit a success story to the database"""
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

def get_approved_success_stories() -> List[Dict]:
    """Retrieve approved success stories"""
    try:
        conn = sqlite3.connect(DATABASE_FILE)
        conn.row_factory = sqlite3.Row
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

def submit_rating(email: str, username: str, rating: int, review: str = "") -> bool:
    """Submit a user rating and review"""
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
    """Calculate average rating from all user ratings"""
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
    """Get most recent user reviews"""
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

def delete_user(email):
    """Delete a user from the database"""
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

def update_user(email, username=None, password=None):
    """Update username or password for a user"""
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

def recommend_meals(user_data: dict, num_meals: int = 3):
    # Extract user trimester and risk level
    trimester = user_data.get("trimester", 1)  # default to 1st if not found
    risk_level = user_data.get("risk_level", "moderate")

    # Apply trimester-based adjustments
    base_calories = 1800  # WHO base requirement
    base_protein = 50  # WHO base requirement

    calorie_adj = nutrition_config["trimester_adjustments"]["calories"][trimester - 1]
    protein_adj = nutrition_config["trimester_adjustments"]["protein"][trimester - 1]

    total_calories = base_calories + calorie_adj
    total_protein = base_protein + protein_adj
    protein_target = user_data.get("protein_target", 48.0)  # e.g. 48g daily
    calorie_target = user_data.get("calorie_target", 1704)  # e.g. 1704 kcal daily

    max_protein_per_meal = protein_target * 0.6 / num_meals  # max ~60% / num_meals

    conn = sqlite3.connect(DATABASE_FILE)
    meals_df = pd.read_sql("SELECT * FROM foods WHERE meal_type != 'Snack'", conn)
    conn.close()

    # Shuffle meals for variety
    meals_df = meals_df.sample(frac=1).reset_index(drop=True)

    meal_list = []
    used_meal_ids = set()

    meal_types = ["Breakfast", "Lunch", "Dinner"]

    for i in range(num_meals):
        # Filter meals that fit protein constraint and not used yet
        candidates = meals_df[
            (meals_df["protein"] <= max_protein_per_meal) &
            (~meals_df["id"].isin(used_meal_ids)) &
            (meals_df["meal_type"] == meal_types[i])
        ]

        if candidates.empty:
            # Relax constraint if no candidates found for meal type
            candidates = meals_df[
                (~meals_df["id"].isin(used_meal_ids)) &
                (meals_df["meal_type"] == meal_types[i])
            ]

        # Pick the meal closest to max_protein_per_meal but not exceeding
        candidates["protein_diff"] = max_protein_per_meal - candidates["protein"]
        candidates = candidates[candidates["protein_diff"] >= 0]
        if candidates.empty:
            # If no meal under max protein, pick lowest protein meal available
            chosen_meal = meals_df[
                (~meals_df["id"].isin(used_meal_ids)) &
                (meals_df["meal_type"] == meal_types[i])
            ].sort_values("protein").iloc[0]
        else:
            chosen_meal = candidates.sort_values("protein_diff").iloc[0]

        used_meal_ids.add(chosen_meal["id"])

        meal_list.append({
            "meal_type": meal_types[i],
            "name": chosen_meal["name"],
            "portion_guide": chosen_meal["portion_guide"],
            "food_group": chosen_meal["food_group"],
            "calories": chosen_meal["calories"],
            "protein": chosen_meal["protein"],
            "carbs": chosen_meal["carbs"],
            "fats": chosen_meal["fats"],
        })

    # Calculate totals
    total_calories = sum(m["calories"] for m in meal_list)
    total_protein = sum(m["protein"] for m in meal_list)
    total_carbs = sum(m["carbs"] for m in meal_list)
    total_fats = sum(m["fats"] for m in meal_list)

    # Format output string
    output = "Your Personalized Meal Plan\n"
    for meal in meal_list:
        output += f"🍽️ {meal['meal_type']}\n\n"
        output += f"• {meal['name']}\n"
        output += f"Portion: {meal['portion_guide']}\n"
        output += f"Food Group: {meal['food_group']}\n\n"
        output += f"Total Calories: {meal['calories']} kcal\n"
        output += f"Protein: {meal['protein']}g\n"
        output += f"Carbs: {meal['carbs']}g\n"
        output += f"Fats: {meal['fats']}g\n\n"

    output += f"🧮 Nutritional Adequacy Summary\n"
    output += f"Calories: {total_calories} kcal out of {calorie_target} kcal ({total_calories / calorie_target * 100:.1f}%)\n"
    output += f"Protein: {total_protein}g out of {protein_target}g ({total_protein / protein_target * 100:.1f}%)\n"
    output += f"Carbs: {total_carbs}g\n"
    output += f"Fats: {total_fats}g\n"

    return output

def recommend_meals(user_data: dict, num_meals: int = 3):
    # Extract user trimester and risk level
    trimester = user_data.get("trimester", 1)  # default to 1st if not found
    risk_level = user_data.get("risk_level", "moderate")

    # Apply trimester-based adjustments
    base_calories = 1800  # WHO base requirement
    base_protein = 50  # WHO base requirement

    calorie_adj = nutrition_config["trimester_adjustments"]["calories"][trimester - 1]
    protein_adj = nutrition_config["trimester_adjustments"]["protein"][trimester - 1]

    total_calories = base_calories + calorie_adj
    total_protein = base_protein + protein_adj
    conn = sqlite3.connect(DATABASE_FILE)
    meals_df = pd.read_sql("SELECT * FROM foods", conn)
    conn.close()

    # Define meal order you want to generate
    meal_types = ["Breakfast", "Lunch", "Dinner"]

    meal_list = []
    items_per_meal = 1

    for i, meal_type in enumerate(meal_types[:num_meals]):
        # Filter for the current meal_type
        filtered_meals = meals_df[meals_df['meal_type'] == meal_type]

        if filtered_meals.empty:
            # No meals available for this meal_type, skip or handle error
            print(f"Warning: No meals found for {meal_type}")
            continue

        # Shuffle and pick the first item (or adjust items_per_meal)
        selected_meals = filtered_meals.sample(n=min(items_per_meal, len(filtered_meals)))

        total_calories = selected_meals["calories"].sum()
        total_protein = selected_meals["protein"].sum()
        total_carbs = selected_meals["carbs"].sum()
        total_fats = selected_meals["fats"].sum()

        meal_list.append({
            "meal_type": meal_type,
            "foods": selected_meals.to_dict('records'),
            "calories": total_calories,
            "protein": total_protein,
            "carbs": total_carbs,
            "fats": total_fats,
        })

    return meal_list


# ===========================
# PREDICTION FUNCTION
# ===========================
def predict_fetal_outcome_and_diet(user_data: Dict) -> Dict:
    weight = user_data.get("Weight (kg)", 60)
    height = user_data.get("Height (cm)", 160)
    bmi = user_data.get("BMI")

    # Calculate BMI if missing
    if bmi is None or bmi == 0:
        height_m = height / 100
        bmi = weight / (height_m ** 2)
    user_data["BMI"] = bmi

    # Build input DataFrame for prediction
    input_row = pd.DataFrame(columns=model_features)
    for col in model_features:
        input_row.at[0, col] = user_data.get(col, 0)

    # Predict numeric class
    predicted_class = rf_model.predict(input_row)[0]

    # Decode label to readable string
    fetal_outcome = le.inverse_transform([predicted_class])[0]

    # Query database for appropriate meal recommendations
    conn = sqlite3.connect(DATABASE_FILE)
    df = pd.read_sql("SELECT * FROM foods", conn)
    conn.close()

    # Match meals based on fetal risk
    if fetal_outcome == "Low Birth Weight":
        meals = df[df["food_group"].str.contains("Protein", case=False)].sample(3)
    elif fetal_outcome == "Preterm Birth":
        meals = df[df["food_group"].str.contains("Iron|Protein", case=False)].sample(3)
    elif fetal_outcome == "Stillbirth":
        meals = df[df["food_group"].str.contains("Omega|Vegetable", case=False)].sample(3)
    else:  # Healthy
        meals = df.sample(3)

    meal_plan = meals[[
        'name', 'portion_guide', 'food_group', 'calories', 'protein', 'carbs', 'fats'
    ]].to_dict(orient="records")

    return {
        "Fetal_Outcome": fetal_outcome,
        "Recommended_Diet": meal_plan
    }

# ===========================
# STREAMLIT UI SETUP
# ===========================
create_tables()  # Initialize database tables

# Initialize session state variables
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

# ===========================
# SIDEBAR CONFIGURATION
# ===========================
st.sidebar.title("Utano Dietician")
st.markdown("<style>h1 {color: #4CAF50;}</style>", unsafe_allow_html=True)

# Display logo image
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

# Set up navigation menu based on login status
if st.session_state['logged_in']:
    menu = ["Home", "View Profile", "Update Profile", "Rate Us", "Share Your Story", "Logout"]
elif st.session_state['admin_logged_in']:
    menu = ["Admin", "Logout"]
else:
    menu = ["Home", "Login", "Sign Up", "Admin"]

choice = st.sidebar.selectbox("Select an option", menu)

# ===========================
# PAGE ROUTING LOGIC
# ===========================
if choice == "Home":
    """Home page with welcome content and success stories"""
    st.title("Welcome to Utano Dietician")
    st.markdown("<style>h1 {color: #4CAF50;}</style>", unsafe_allow_html=True)

    # Display pregnancy nutrition image
    img = Image.open("images/pregnancy_nutrition.png")
    img = img.resize((300, 200))
    st.image(img)

    # Display average rating with stars
    avg_rating = get_average_rating()
    if avg_rating > 0:
        st.subheader(f"⭐ Average Rating: {avg_rating:.1f}/5")

        full_stars = int(avg_rating)
        half_star = 1 if (avg_rating - full_stars) >= 0.5 else 0
        empty_stars = 5 - full_stars - half_star

        stars = "★" * full_stars + "½" * half_star + "☆" * empty_stars
        st.markdown(f"<h3 style='color: gold;'>{stars}</h3>", unsafe_allow_html=True)

        # Display recent reviews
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

    # Display personalized welcome or general info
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
        st.markdown("""
            ### Your Personalized Pregnancy Nutrition Guide

            Utano Dietician provides customized nutrition recommendations based on your:
            - Pregnancy trimester
            - Health profile
            - Medical conditions
            - Activity level

            Get started by creating an account or logging in!
        """)

        # Display success stories
        with st.expander("Success Stories", expanded=True):
            stories = get_approved_success_stories()

            if stories:
                cols = st.columns(3)
                for idx, story in enumerate(stories[:3]):
                    with cols[idx % 3]:
                        st.markdown(f"""
                            **{story['username']}**  
                            *"{story['story']}"*  
                            <small>{story['submission_date']}</small>
                        """, unsafe_allow_html=True)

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
                st.info("No success stories yet. Be the first to share your experience!")

elif choice == "Rate Us":
    """Page for users to submit ratings and reviews"""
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

elif choice == "Sign Up":
    """User registration page"""
    st.subheader("Create an Account")

    email = st.text_input("Email")
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    re_enter_password = st.text_input("Re-enter Password", type="password")

    if st.button("Create Account"):
        errors = []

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

        if errors:
            for error in errors:
                st.error(error)
        else:
            insert_user(email, username, password)
            st.success("✅ Account created successfully! Please login.")
            st.balloons()
            st.rerun()

elif choice == "Login":
    """User login page"""
    st.subheader("Login")

    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.session_state.get('logged_in'):
        with st.form("success_story_form"):
            st.write("### Share Your Success Story")
            user_story = st.text_area(
                "Your experience with Utano Dietician",
                placeholder="How has our system helped you?",
                max_chars=500
            )

            if st.form_submit_button("Submit Story"):
                if user_story.strip():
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

    if st.button("Login"):
        st.balloons()
        user = get_user_by_username(username)

        if user and user[2] == password:
            st.session_state['logged_in'] = True
            st.session_state['email'] = user[0]
            st.session_state['username'] = user[1]
            st.success("✅ Logged in successfully!")
            st.rerun()
        else:
            st.error("❌ Invalid username or password")

elif choice == "View Profile":
    """Page displaying user profile and recommendations"""
    if not st.session_state['logged_in']:
        st.warning("⚠️ Please login first")
    else:
        email = st.session_state['email']
        user = get_user_by_email(email)

        if not user:
            st.error("❌ User not found")

        profile_complete = all([
            user[3],
            user[4],
            user[5] is not None,
            user[6] is not None,
            user[7] is not None
        ])
        if not profile_complete:
            st.subheader("Complete Your Profile")
            st.info(
                "To receive personalized recommendations, please complete your profile. Use the sidebar to navigate and select 'Update Profile' to fill out the form.")
            st.stop()

        try:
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

                # Prepare user data for prediction
                user_data_for_prediction = {
                    "Age": user[5],
                    "Weight (kg)": user[6],
                    "Height (cm)": user[7],
                    "Trimester": user[8],
                    "Medical_conditions": user[9] if user[9] else "None",
                    "Activity_level": user[10],
                }

                prediction_result = predict_fetal_outcome_and_diet(user_data_for_prediction)

                st.subheader("Your Recommendations:")
                st.write(f"**Fetal Outcome:** {prediction_result['Fetal_Outcome']}")

                st.write("**Recommended Diet:**")

                recommended_diet = prediction_result.get("Recommended_Diet", [])

                if recommended_diet:
                    for i, meal in enumerate(recommended_diet, 1):
                        with st.expander(f"🍽️ Meal {i}: {meal['name']}", expanded=False):
                            st.markdown(f"**Portion:** {meal['portion_guide']}")
                            st.markdown(f"**Food Group:** {meal['food_group']}")
                            st.markdown(f"**Calories:** {meal['calories']} kcal")
                            st.markdown(f"**Protein:** {meal['protein']}g")
                            st.markdown(f"**Carbs:** {meal['carbs']}g")
                            st.markdown(f"**Fats:** {meal['fats']}g")
                else:
                    st.warning("No diet recommendations available at the moment.")

            with tab2:
                st.subheader("Your Personalized Meal Plan")
                user_data = {
                    "weight": user[6],
                    "trimester": user[8],
                    "activity_level": user[10]
                }

                try:
                    meals = recommend_meals(user_data)

                    if meals:
                        total_calories = sum(meal["calories"] for meal in meals)
                        total_protein = sum(meal["protein"] for meal in meals)
                        total_carbs = sum(meal["carbs"] for meal in meals)
                        total_fats = sum(meal["fats"] for meal in meals)

                        for meal in meals:
                            with st.expander(f"🍽️ {meal['meal_type']}", expanded=True):
                                for food in meal["foods"]:
                                    st.markdown(f"**• {food['name']}**  \n"
                                                f"Portion: {food.get('portion_guide', 'N/A')}  \n"
                                                f"Food Group: {food['food_group']}")

                                st.markdown(f"**Total Calories:** {meal['calories']:.0f} kcal")
                                st.markdown(f"**Protein:** {meal['protein']:.1f}g")
                                st.markdown(f"**Carbs:** {meal['carbs']:.1f}g")
                                st.markdown(f"**Fats:** {meal['fats']:.1f}g")

                                nutrition_cols = st.columns(3)
                                with nutrition_cols[0]:
                                    st.metric("Protein", f"{meal['protein']}g")
                                with nutrition_cols[1]:
                                    st.metric("Carbs", f"{meal['carbs']}g")
                                with nutrition_cols[2]:
                                    st.metric("Fats", f"{meal['fats']}g")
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
