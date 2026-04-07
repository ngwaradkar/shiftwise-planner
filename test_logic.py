import pandas as pd
from app import run_scheduler, get_line_rate

def test_logic():
    print("Testing Logic...")
    
    # 1. Test Cycle Time Mapping
    assert get_line_rate("Arjun-1") == 10
    assert get_line_rate("arjun-2/4") == 13
    assert get_line_rate("Autoline") == 32
    print("Cycle Time Mapping: PASS")
    
    # 2. Test Waterfall Calculation
    data = [
        {
            'Line Name': 'Arjun-1',
            'Part Number': 'P1',
            'Description': 'D1',
            'Plan Qty': 100, # 100 * 10 = 1000 mins
            'Major Setup': 0, 'Minor Setup': 0 # Deduct 60
        },
        # Shift 1 (470) - 60 = 410 avail.
        # P1 takes 410 -> 41 parts.
        # Rem S1: 0.
        # Shift 2 (470). 
        # P1 needs 59 more. 59 * 10 = 590 mins.
        # S2 takes 47 parts = 470 mins.
        # Rem S2: 0.
        # Shift 3 (380).
        # P1 needs 12 more. 12 * 10 = 120 mins.
        # S3 takes 12 parts.
        # Rem S3: 380 - 120 = 260.
        
        {
            'Line Name': 'Arjun-1', # Cont.
            'Part Number': 'P2',
            'Description': 'D2',
            'Plan Qty': 10, # 10 * 10 = 100 mins.
            'Major Setup': 0, 'Minor Setup': 0 # Deduct 60 (standard)
        }
        # S3 has 260 left.
        # Deduct 60 setup -> 200 left.
        # P2 needs 100 mins.
        # Fits in S3.
        # Rem S3: 100.
    ]
    
    df = pd.DataFrame(data)
    res, err = run_scheduler(df)
    
    if err:
        print(f"Algorithm Error: {err}")
        return

    # Check P1
    p1 = res.iloc[0]
    print("\nPart 1 Results:")
    print(f"S1: {p1['Shift 1 Plan']} (Exp: 41)")
    print(f"S2: {p1['Shift 2 Plan']} (Exp: 47)")
    print(f"S3: {p1['Shift 3 Plan']} (Exp: 12)")
    
    # Check P2
    p2 = res.iloc[1]
    print("\nPart 2 Results:")
    print(f"S1: {p2['Shift 1 Plan']} (Exp: 0)")
    print(f"S2: {p2['Shift 2 Plan']} (Exp: 0)")
    print(f"S3: {p2['Shift 3 Plan']} (Exp: 10)")
    
    # 3. Test Autoline Shift 3 = 0
    data_auto = [
        {
            'Line Name': 'Autoline',
            'Part Number': 'A1',
            'Description': 'Test',
            'Plan Qty': 100, # Cycle 32
            'Major Setup': 0, 'Minor Setup': 0
        }
    ]
    # S1 (470) - 60 = 410 / 32 = 12 parts (384 mins). Rem: 26.
    # S2 (470). 470 // 32 = 14 parts (448 mins). Rem: 22.
    # S3 (0).
    
    df_auto = pd.DataFrame(data_auto)
    res_auto, _ = run_scheduler(df_auto)
    a1 = res_auto.iloc[0]
    print("\nAutoline Results:")
    print(f"S1: {a1['Shift 1 Plan']} (Exp: 12)")
    print(f"S2: {a1['Shift 2 Plan']} (Exp: 14)")
    print(f"S3: {a1['Shift 3 Plan']} (Exp: 0)")
    print(f"Total: {a1['Total Plan Qty']}")

    # 4. Test Case Insensitivity & Setup Logic
    print("\nTest 4: Setup Logic & Case Insensitivity")
    data_setup = [
        {
            'Line number': 'Arjun-1', # User col name
            'part Number': 'S1',
            'Plan Qty': 1000,
            'Major': 1, # Should map to Major Setup
            'minor': 0
        }
    ]
    # S1 Cap (470). Major -> Ded 30. Net Cap 440.
    # Consume 240 setup. Rem: 200 mins.
    # Rate 10 PPM. 200 mins * 10 = 2000 parts.
    # So 1000 parts SHOULD fit in S1 easily.
    # Wait, 1000 parts / 10 PPM = 100 mins.
    # 100 < 200. Yes.
    
    # Let's try to overflow S1.
    # Plan 3000 parts.
    # Time needed = 300 mins.
    # S1 avail = 200 mins -> 2000 parts.
    # S2 avail = 470 - 60 (Std Ded) = 410 mins -> 4100 parts.
    # So 3000 parts: 2000 in S1, 1000 in S2.
    
    data_setup[0]['Plan Qty'] = 3000
    df_setup = pd.DataFrame(data_setup)
    res_setup, _ = run_scheduler(df_setup)
    s1 = res_setup.iloc[0]
    
    print(f"Start S1: 2000 expected. Got: {s1['Shift 1 Plan']}")
    print(f"Start S2: 1000 expected. Got: {s1['Shift 2 Plan']}")

if __name__ == "__main__":
    test_logic()
