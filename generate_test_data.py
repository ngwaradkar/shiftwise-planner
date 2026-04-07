import pandas as pd

data = [
    {
        'Sr. No.': 1,
        'Line Name': 'Arjun-1',
        'Part Number': 'Q.679.010.0.00',
        'Part Description': 'M&M D35 3.5L MAIN BRG UPPER, STD, 652N',
        'Total Plan Qty': 4200,
        'Major Setup': 0,
        'Minor Setup': 0
    },
    {
        'Sr. No.': 2,
        'Line Name': 'Arjun-1',
        'Part Number': 'Q.679.020.0.00',
        'Part Description': 'M&M D35 3.5L MAIN BRG LOWER, STD, 662N',
        'Total Plan Qty': 1138,
        'Major Setup': 1,
        'Minor Setup': 0
    },
    {
        'Sr. No.': 3,
        'Line Name': 'Autoline',
        'Part Number': 'AUTO-001',
        'Part Description': 'Shift 3 Zero Test',
        'Total Plan Qty': 20,
        'Major Setup': 0,
        'Minor Setup': 0
    }
]

df = pd.DataFrame(data)
df.to_excel('test_plan.xlsx', index=False)
print("Test file created.")
