import pandas as pd
import requests
import json


BRANCH_NAME = input("Enter Branch name:").strip()
BRANCH_GUID = None


# Load branches
with open('data/branches.json', "r", encoding="utf-8") as f:
    branches = json.load(f) 




for branch in branches:
    if branch['name'] == BRANCH_NAME:
        BRANCH_GUID = branch["guid"]
        print(BRANCH_GUID)
        
        # Get students data
        response = requests.get(f"https://api1.sstli.com/api/StudentStudyInfo/by-branch/{BRANCH_GUID}")
        print(response.status_code)
        
        # Add branch name to each student
        students = response.json()
        students_df = pd.DataFrame(students)
        students_df["branch"] =  BRANCH_NAME
        
        print(students_df.head())

students_df.to_excel(f"data/{BRANCH_NAME}_students.xlsx")
print(f"{BRANCH_NAME} students save succesfully")
# print(df_new.columns)
# print(df_new.head(24))




# 


# df = pd.load("data")
# df = pd.DataFrame(data)
# df.to_json("data/branchs.json",orient='records')
# 
# print(df_new)



# response = requests.get("https://api1.sstli.com/api/StudentStudyInfo/by-branch/47fa287e-2517-4424-b58f-bd67f9a042d9")


# # print(data)
# print(type(data))
# ids =[]
# # for student in data:
# #     print(student)
    
# # print(df.head(5))
# print(df.columns)