import pandas as pd
import requests
import json
import pathlib

# BRANCH_NAME = input("Enter Branch name:").strip()


# Load branches
with open('data/branches.json', "r", encoding="utf-8") as f:
    branches = json.load(f) 

def get_students_all_branches():
    count = 0 
    for branch in branches:
        if pathlib.Path(f"data/{branch['name']}_students.xlsx").exists():
            print("Branch data already exist")
            continue
        response = requests.get(f"https://api1.sstli.com/api/StudentStudyInfo/by-branch/{branch['guid']}")
        print(response.status_code)
        students = response.json()
        students_df = pd.DataFrame(students)
        students_df["branch"] =  branch['name']
            
        students_df.to_excel(f"data/{branch['name']}_students.xlsx")
        # count += 1
        # print(f"{count}/{len(branches)} branches saved")
        print(f"{branch['name']} students save succesfully")
        return 


def get_students(BRANCH_NAME):
    BRANCH_GUID = None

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
    return print(f"{BRANCH_NAME} students save succesfully")



def main():
    
        get_students_all_branches()
        
        
if __name__ == "__main__":
    main()
