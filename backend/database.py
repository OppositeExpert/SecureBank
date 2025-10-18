# In backend/database.py

import mysql.connector

# Connect to the MySQL database
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="Pass@#123",
    database="banking"
)
cursor = conn.cursor()

# Drop existing tables to ensure a clean slate
cursor.execute('DROP TABLE IF EXISTS transactions')
cursor.execute('DROP TABLE IF EXISTS investments') #This is a leftover from our previous attempt, good to keep for cleanup
cursor.execute('DROP TABLE IF EXISTS accounts')
cursor.execute('DROP TABLE IF EXISTS users')

# Create the 'users' table
cursor.execute('''
CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL
)
''')

# Create the 'accounts' table with updated column types for encryption
cursor.execute('''
CREATE TABLE accounts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    account_name VARCHAR(512) NOT NULL, -- Changed for encryption
    balance VARCHAR(512) NOT NULL,      -- Changed for encryption
    FOREIGN KEY (user_id) REFERENCES users (id)
)
''')

# Create the 'transactions' table with updated column types for encryption
cursor.execute('''
CREATE TABLE transactions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    asset_name VARCHAR(512) NOT NULL,     -- Changed for encryption
    quantity VARCHAR(512) NOT NULL,       -- Changed for encryption
    purchase_price VARCHAR(512) NOT NULL, -- Changed for encryption
    purchase_date DATE NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
)
''')

print("Database and tables re-created successfully with encryption-ready schema.")

conn.commit()
cursor.close()
conn.close()