import pandas as pd
import numpy as np

np.random.seed(42)
n = 50000

# Categorical Options
medical_conditions = ['None', 'Gestational Diabetes', 'Preeclampsia', 'Anemia']
activity_levels = ['Low', 'Moderate', 'High']
diet_names = ['Balanced', 'High Protein', 'Low Carb', 'Iron Rich', 'Vegetarian']

df = pd.DataFrame({
    'Age': np.random.randint(18, 45, n),
    'Fat': np.random.uniform(30, 100, n),
    'Glucose': np.random.uniform(70, 180, n),
    'Carbohydrates': np.random.uniform(150, 300, n),
    'Vitamins': np.random.uniform(10, 50, n),
    'Sugar': np.random.uniform(20, 100, n),
    'Weight (kg)': np.random.uniform(45, 120, n),
    'Height (cm)': np.random.uniform(145, 180, n),
    'Trimester': np.random.choice([1, 2, 3], n),
    'Fiber': np.random.uniform(15, 40, n),
    'Water_Intake (L)': np.random.uniform(1.5, 3.5, n),
    'Calcium': np.random.uniform(500, 1300, n),
    'Iron': np.random.uniform(10, 50, n),
    'Omega-3 Fatty Acids': np.random.uniform(0.2, 2.5, n),
    'Folate (Folic Acid)': np.random.uniform(200, 800, n),
    'Zinc': np.random.uniform(5, 20, n),
    'BP_Systolic': np.random.randint(90, 160, n),
    'BP_Diastolic': np.random.randint(60, 100, n),
    'Heart_Rate': np.random.randint(60, 120, n),
    'Hemoglobin': np.random.uniform(8, 15, n),
    'Activity_level': np.random.choice(activity_levels, n),
    'Medical_conditions': np.random.choice(medical_conditions, n),
    'Diet_name': np.random.choice(diet_names, n)
})

# Calculate BMI and Proteins
df['BMI'] = df['Weight (kg)'] / ((df['Height (cm)'] / 100) ** 2)
df['Proteins'] = np.random.uniform(40, 100, n)
df['Calories'] = df['Fat'] * 9 + df['Carbohydrates'] * 4 + df['Proteins'] * 4

# Add Weight Status
def weight_status(bmi):
    if bmi < 18.5:
        return 'Underweight'
    elif 18.5 <= bmi < 25:
        return 'Normal'
    elif 25 <= bmi < 30:
        return 'Overweight'
    else:
        return 'Obese'
df['Weight_status'] = df['BMI'].apply(weight_status)
df['Recommended_diet'] = df['Diet_name']

# Add noise to simulate real-world messiness
noise_cols = ['Glucose', 'BMI', 'Sugar', 'Heart_Rate', 'Hemoglobin']
for col in noise_cols:
    df[col] += np.random.normal(0, 5, n)

# Realistic but probabilistic outcome assignment
def assign_outcome(row):
    if row['Folate (Folic Acid)'] < 300 and row['BP_Systolic'] > 140:
        return np.random.choice(['Preterm Birth', 'Healthy'], p=[0.7, 0.3])
    elif row['Hemoglobin'] < 10 and row['Heart_Rate'] > 100:
        return np.random.choice(['Stillbirth', 'Healthy'], p=[0.6, 0.4])
    elif row['BMI'] > 30 and row['Glucose'] > 140 and row['Sugar'] > 60:
        return np.random.choice(['Low Birth Weight', 'Healthy'], p=[0.65, 0.35])
    else:
        return np.random.choice(['Healthy', 'Preterm Birth', 'Stillbirth', 'Low Birth Weight'], p=[0.8, 0.07, 0.07, 0.06])

df['Fetal_Outcome'] = df.apply(assign_outcome, axis=1)

# Export
df.to_csv("pregnancy_nutrition_dataset_realistic.csv", index=False)
print("✅ Generated: pregnancy_nutrition_dataset_realistic.csv")
