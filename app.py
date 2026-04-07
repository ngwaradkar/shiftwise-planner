import streamlit as st
import pandas as pd
import io
import time

# --- Configuration & Styles ---
st.set_page_config(page_title="ShiftWise Planner", page_icon="📅", layout="wide")

# Load Custom CSS
def load_css(file_name):
    with open(file_name) as f:
        st.markdown(f'<style>{f.read()}</style>', unsafe_allow_html=True)

try:
    load_css("assets/style.css")
except FileNotFoundError:
    st.warning("CSS file not found. Using default styles.")

# --- Session State Config ---
DEFAULT_LINE_RATES = {
    'ARJUN-1': 10, 'ARJUN-2': 11, 'ARJUN-3': 11, 'ARJUN-4': 11,
    'ARJUN-5': 9, 'ARJUN-6': 27, 'ARJUN-7': 9, 'ARJUN-8': 11,
    'ARJUN-10': 7, 'ARJUN-11': 10, 'ARJUN-12': 10, 'ARJUN-9': 12,
    'AUTOLINE': 32
}

DEFAULT_SHIFT_CAPS = {
    's1': 470, 's2': 470, 's3': 380, 's3_autoline': 0
}

if 'line_rates' not in st.session_state:
    st.session_state.line_rates = DEFAULT_LINE_RATES.copy()
if 'shift_caps' not in st.session_state:
    st.session_state.shift_caps = DEFAULT_SHIFT_CAPS.copy()

# --- Constants & Logic ---

def get_line_sort_key(line_name):
    line_name = str(line_name).upper().strip()
    if line_name.startswith("ARJUN-"):
        try:
            return (0, int(line_name.split("-")[1]))
        except:
            return (0, 999)
    if "AUTOLINE" in line_name: return (1, 0)
    return (2, line_name)

def get_line_rate(line_name):
    if not isinstance(line_name, str):
        return 0
    norm = line_name.strip().upper()
    # Handle composite keys from previous if strictly needed, but current list is specific.
    # Map composites if they appear
    if 'ARJUN-2/4' in norm: return st.session_state.line_rates.get('ARJUN-2', 13)
    if 'ARJUN-3/8' in norm: return st.session_state.line_rates.get('ARJUN-3', 11)
    if 'ARJUN-5/7' in norm: return st.session_state.line_rates.get('ARJUN-5', 9)
    
    return st.session_state.line_rates.get(norm, 0)

def get_shift_capacities(line_name):
    norm = line_name.strip().upper()
    caps = st.session_state.shift_caps
    s1, s2, s3 = caps['s1'], caps['s2'], caps['s3']
    if 'AUTOLINE' in norm:
        s3 = caps['s3_autoline']
    return [s1, s2, s3]

def run_scheduler(df):
    output_data = []
    
    # State tracking per Line
    # line_states[line] = {
    #   'shifts': [
    #       {'total': 470, 'deduction': 60, 'used': 0},
    #       {'total': 470, 'deduction': 60, 'used': 0},
    #       {'total': 380, 'deduction': 60, 'used': 0}
    #   ],
    #   'current_shift_idx': 0
    # }
    line_states = {}

    # Map User Columns
    col_map = {
        'Line Name': 'Line Name',
        'Part Number': 'Part Number',
        'Total Plan Qty': 'Plan Qty',
        'Major Setup': 'Major Setup',
        'Minor Setup': 'Minor Setup',
        'Part Description': 'Description'
    }
    
    # Normalize input
    # Normalize input: strip whitespace and lowercase for mapping
    # Create a mapping from lower-cased input columns to actual column names
    input_cols_lower = {c.strip().lower(): c for c in df.columns}
    
    # Map from our expected keys (which are user-friendly) to internal canonical names
    # col_map keys are the 'expected' user columns.
    # We should iterate user columns and map them.
    
    # Helper to find column case-insensitively
    def find_col(target):
        return input_cols_lower.get(target.strip().lower())

    df_norm = df.copy()
    for user_col_key, internal_col in col_map.items():
        actual_col = find_col(user_col_key)
        if actual_col:
            df_norm.rename(columns={actual_col: internal_col}, inplace=True)
            
    required = ['Line Name', 'Plan Qty']
    missing_cols = [col for col in required if col not in df_norm.columns]
    if missing_cols:
         return None, f"**Upload Error:** Missing required columns: {missing_cols}. Ensure your Excel matches the expected keys."

    for idx, row in df_norm.iterrows():
        line_raw = str(row['Line Name'])
        line_key = line_raw.strip().upper()
        
        # Initialize Line State
        if line_key not in line_states:
            caps = get_shift_capacities(line_key) # [470, 470, 380 or 0]
            line_states[line_key] = {
                'shifts': [
                    {'total': caps[0], 'deduction': 60, 'used': 0},
                    {'total': caps[1], 'deduction': 60, 'used': 0},
                    {'total': caps[2], 'deduction': 60, 'used': 0}
                ],
                'shift_idx': 0
            }
            
        state = line_states[line_key]
        
        # Parse Row Data
        try:
            plan_qty = float(row['Plan Qty'])
        except:
            plan_qty = 0
            
        # Robust parsing for Setup Flags
        def check_flag(val):
            s_val = str(val).strip().lower()
            if s_val in ['1', '1.0', 'yes', 'true', 'major', 'minor']:
                return True
            try:
                return float(val) > 0
            except:
                return False

        major_input = row.get('Major Setup', 0)
        minor_input = row.get('Minor Setup', 0)
        
        is_major = check_flag(major_input)
        is_minor = check_flag(minor_input)
        
        rate = get_line_rate(line_key)
        if rate <= 0: rate = 1
        
        # 1. Handle Setup Time Execution
        # Logic: If Major -> Cost 240, Shift Deduction becomes 30.
        # Logic: If Minor -> Cost 60, Shift Deduction becomes 45.
        
        setup_mins_needed = 0
        if is_major:
            setup_mins_needed = 240
        elif is_minor:
            setup_mins_needed = 60
            
        # Helper to consume time
        def consume_time(minutes_to_consume, is_setup_part):
            consumed_s1 = 0
            consumed_s2 = 0
            consumed_s3 = 0
            
            nonlocal state, is_major, is_minor
            
            while minutes_to_consume > 0 and state['shift_idx'] < 3:
                s_idx = state['shift_idx']
                shift = state['shifts'][s_idx]
                
                # Apply Dynamic Deduction Rules for CURRENT shift if this part touches it
                # Logic: If this part has major setup, the shift it falls in gets deduction=30.
                if is_major:
                    shift['deduction'] = 30
                elif is_minor and shift['deduction'] > 45:
                    shift['deduction'] = 45
                    
                # Calculate Availability
                capacity = max(0, shift['total'] - shift['deduction'])
                remaining = max(0, capacity - shift['used'])
                
                if remaining <= 0:
                    state['shift_idx'] += 1
                    continue
                    
                can_take = min(minutes_to_consume, remaining)
                
                # Update State
                shift['used'] += can_take
                minutes_to_consume -= can_take
                
                # Track what we did (for return)
                if s_idx == 0: consumed_s1 += can_take
                elif s_idx == 1: consumed_s2 += can_take
                elif s_idx == 2: consumed_s3 += can_take
                
                # If we used up specific minutes but still have "remaining" capacity, we stay in shift.
                # If we filled the shift (remaining almost 0), we move next?
                # Actually logic is 'while minutes_to_consume > 0'. 
                # If we consumed all we needed, we stop.
                
                if minutes_to_consume > 0:
                    # We ran out of space in this shift
                    state['shift_idx'] += 1
                    
            return consumed_s1, consumed_s2, consumed_s3, minutes_to_consume
            
        # Execute Setup First (if any)
        # We don't record setup "qty", but we consume time.
        if setup_mins_needed > 0:
            consume_time(setup_mins_needed, is_setup_part=True)
            
        # Execute Production
        # Rate is PARTS PER MINUTE (PPM)
        # Time Needed = Parts / Rate
        total_time_needed = plan_qty / rate
        
        t1, t2, t3, leftover_time = consume_time(total_time_needed, is_setup_part=False)
        
        q1 = int(t1 * rate)
        q2 = int(t2 * rate)
        q3 = int(t3 * rate)
        
        # Rounding artifacts? 
        # If perfect fit: q1+q2+q3 approx plan_qty.
        # If leftover_time > 0, we missed some.
        
        row_res = row.copy()
        row_res['major'] = '1' if is_major else ''  # Output column
        row_res['minor'] = '1' if is_minor else ''  # Output column
        row_res['Shift 1 Plan'] = q1
        row_res['Shift 2 Plan'] = q2
        row_res['Shift 3 Plan'] = q3
        row_res['Total Plan Qty'] = q1 + q2 + q3
        
        output_data.append(row_res)
        
    return pd.DataFrame(output_data), None

# --- UI ---

st.title("🚀 Production Planner (1 Day)")
st.markdown("### Waterfall Logic | High-Speed Lines")

# Dynamic Settings Sidebar
st.sidebar.header("⚙️ Dynamic Settings")
with st.sidebar.expander("🕒 Shift Capacities (mins)", expanded=False):
    st.session_state.shift_caps['s1'] = st.number_input("Shift 1", value=st.session_state.shift_caps['s1'], step=10)
    st.session_state.shift_caps['s2'] = st.number_input("Shift 2", value=st.session_state.shift_caps['s2'], step=10)
    st.session_state.shift_caps['s3'] = st.number_input("Shift 3 (Standard)", value=st.session_state.shift_caps['s3'], step=10)
    st.session_state.shift_caps['s3_autoline'] = st.number_input("Shift 3 (Autoline)", value=st.session_state.shift_caps['s3_autoline'], step=10)

if st.sidebar.button("🔄 Reset to Default Rates"):
    if 'line_rates' in st.session_state: del st.session_state.line_rates
    if 'shift_caps' in st.session_state: del st.session_state.shift_caps
    st.rerun()

with st.sidebar.expander("⚙️ Line Rates (parts/min)", expanded=False):
    sorted_lines = sorted(st.session_state.line_rates.keys(), key=get_line_sort_key)
    for line in sorted_lines:
        st.session_state.line_rates[line] = st.number_input(line, value=st.session_state.line_rates[line], step=1)

# --- Dashboard: Reference Data ---
with st.expander("ℹ️ **Process Parameters & Logic Reference**", expanded=True):
    t1, t2 = st.tabs(["⚙️ Line Rates (Cycle Time)", "📏 Planning Logic"])
    
    with t1:
        st.markdown("**Cycle Time = Parts Per Minute**")
        # Display Cycle Times
        ct_data = st.session_state.line_rates
        
        # Create columns for better view
        cols = st.columns(6)
        sorted_ct = sorted(ct_data.items(), key=lambda x: get_line_sort_key(x[0]))
        for i, (line, rate) in enumerate(sorted_ct):
            c = cols[i % 6]
            c.metric(label=line, value=f"{rate} pc/min")

    with t2:
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("#### 🕒 Shift Capacity")
            caps = st.session_state.shift_caps
            st.info(f"""
            - **Shift 1**: {caps['s1']} mins
            - **Shift 2**: {caps['s2']} mins
            - **Shift 3**: {caps['s3']} mins
            *(Autoline Shift 3: {caps['s3_autoline']} mins)*
            """)
            
        with c2:
            st.markdown("#### 🔧 Setup Times")
            st.warning("""
            **Time Consumed** (Plan Execution):
            - **Major Setup**: 240 mins
            - **Minor Setup**: 60 mins
            """)
            
        with c3:
            st.markdown("#### 📉 Tool Change Deduction")
            st.success("""
            **Shift Availability Adjustment**:
            - **Standard**: -60 mins / shift
            - **If Major**: -30 mins
            - **If Minor**: -45 mins
            """)

st.markdown("---")

from datetime import date

# ... (Previous logic up to run_scheduler)

def create_production_excel(df, plan_date_str):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
        workbook = writer.book
        worksheet = workbook.add_worksheet('Production Plan')
        
        # --- Formats ---
        title_format = workbook.add_format({
            'bold': True, 'font_size': 16, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#1f4e78', 'font_color': 'white', 'border': 1
        })
        subtitle_format = workbook.add_format({
            'bold': True, 'font_size': 12, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#ddebf7', 'border': 1
        })
        header_format = workbook.add_format({
            'bold': True, 'text_wrap': True, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#fff2cc', 'border': 1
        })
        data_format = workbook.add_format({
            'border': 1, 'align': 'center', 'valign': 'vcenter'
        })
        number_format = workbook.add_format({
            'border': 1, 'align': 'center', 'valign': 'vcenter', 'num_format': '#,##0'
        })
        line_total_format = workbook.add_format({
            'bold': True, 'bg_color': '#ffff00', 'border': 1, 'align': 'center', 'num_format': '#,##0'
        })
        grand_total_format = workbook.add_format({
            'bold': True, 'bg_color': '#e2efda', 'border': 1, 'align': 'center', 'num_format': '#,##0'
        })
        
        # --- Helper for Sorting ---
        # Using global get_line_sort_key

        # Sort DF
        # Sort DF with explicit stability
        # We copy to avoid modifying the displayed dataframe
        df_proc = df.copy()
        df_proc['original_idx'] = df_proc.index
        df_proc['sort_key'] = df_proc['Line Name'].apply(get_line_sort_key)
        
        # Sort by Line Logic first, then by input Sequence (original_idx)
        df_sorted = df_proc.sort_values(by=['sort_key', 'original_idx']).drop(columns=['sort_key', 'original_idx'])

        # Separate Groups
        offline_keywords = ['MIBA', 'KS']
        is_offline = df_sorted['Line Name'].apply(lambda x: any(k in str(x).upper() for k in offline_keywords))
        
        main_df = df_sorted[~is_offline]
        offline_df = df_sorted[is_offline]

        # --- Title Section ---
        worksheet.merge_range('A1:N1', 'KSPG AUTOMOTIVE - DAILY PRODUCTION PLAN', title_format)
        worksheet.merge_range('A2:N2', f'Plan Date: {plan_date_str}', subtitle_format)
        
        # --- Headers ---
        # --- Headers ---
        headers = [
            'Line Name', 'Part Number', 'Description', 
            'Planned Qty', 'major', 'minor', 
            'Shift 1 Plan', 'Actual', 'Shift 2 Plan', 'Actual', 'Shift 3 Plan', 'Actual', 
            'Total Plan Qty', 'Actual Achievment'
        ]
        
        start_row = 3
        for col_num, header in enumerate(headers):
            worksheet.write(start_row, col_num, header, header_format)
            
        current_row = start_row + 1
        
        # --- Helper to Write Block ---
        def write_block(block_df, calculate_grand_total=False):
            nonlocal current_row
            
            # Aggregate stats for the whole block (e.g. Grand Total)
            block_sum_plan = 0
            block_sum_s1 = 0
            block_sum_s2 = 0
            block_sum_s3 = 0
            block_sum_total = 0
            
            # Group by Line to create Line Subtotals
            # Since df is sorted, we can use simple iteration or groupby
            # But groupby won't respect our custom sort order unless we are careful.
            # Using itertools.groupby or just pandas groupby with sort=False
            
            # Ensure we iterate in the sorted order of main_df
            seen_lines = []
            for line, group in block_df.groupby('Line Name', sort=False):
                line_sum_plan = 0
                line_sum_s1 = 0
                line_sum_s2 = 0
                line_sum_s3 = 0
                line_sum_total = 0
                
                for idx, row in group.iterrows():
                    worksheet.write(current_row, 0, row.get('Line Name', ''), data_format)
                    worksheet.write(current_row, 1, row.get('Part Number', ''), data_format)
                    worksheet.write(current_row, 2, row.get('Description', ''), data_format)
                    
                    p_qty = row.get('Plan Qty', 0)
                    s1_qty = row.get('Shift 1 Plan', 0)
                    s2_qty = row.get('Shift 2 Plan', 0)
                    s3_qty = row.get('Shift 3 Plan', 0)
                    t_qty = row.get('Total Plan Qty', 0)
                    
                    # Columns: 
                    # 0: Line, 1: Part, 2: Desc
                    # 3: Plan Qty
                    # 4: Major, 5: Minor
                    # 6: S1, 7: Act
                    # 8: S2, 9: Act
                    # 10: S3, 11: Act
                    # 12: Total, 13: Act Ach
                    
                    worksheet.write_number(current_row, 3, p_qty, number_format)
                    worksheet.write(current_row, 4, row.get('major', ''), data_format)
                    worksheet.write(current_row, 5, row.get('minor', ''), data_format)
                    
                    worksheet.write_number(current_row, 6, s1_qty, number_format)
                    worksheet.write(current_row, 7, "", data_format) # Actual
                    worksheet.write_number(current_row, 8, s2_qty, number_format)
                    worksheet.write(current_row, 9, "", data_format) # Actual
                    worksheet.write_number(current_row, 10, s3_qty, number_format)
                    worksheet.write(current_row, 11, "", data_format) # Actual
                    worksheet.write_number(current_row, 12, t_qty, number_format)
                    worksheet.write(current_row, 13, "", data_format) # Actual achievement
                    
                    line_sum_plan += p_qty
                    line_sum_s1 += s1_qty
                    line_sum_s2 += s2_qty
                    line_sum_s3 += s3_qty
                    line_sum_total += t_qty
                    
                    current_row += 1
                
                # Write Line Total Row
                # Merge A(0) to F(5) for "Line Total" label? No, label is typically first few.
                # Headers: Line(0), Part(1), Desc(2), Plan(3), Maj(4), Min(5), S1(6), A(7), S2(8), A(9), S3(10), A(11), Tot(12), AA(13)
                
                worksheet.merge_range(current_row, 0, current_row, 2, f"{line} Total", line_total_format)
                worksheet.write_number(current_row, 3, line_sum_plan, line_total_format)
                worksheet.write(current_row, 4, "", line_total_format)
                worksheet.write(current_row, 5, "", line_total_format)
                worksheet.write_number(current_row, 6, line_sum_s1, line_total_format)
                worksheet.write(current_row, 7, "", line_total_format)
                worksheet.write_number(current_row, 8, line_sum_s2, line_total_format)
                worksheet.write(current_row, 9, "", line_total_format)
                worksheet.write_number(current_row, 10, line_sum_s3, line_total_format)
                worksheet.write(current_row, 11, "", line_total_format)
                worksheet.write_number(current_row, 12, line_sum_total, line_total_format)
                worksheet.write(current_row, 13, "", line_total_format)
                current_row += 1
                
                block_sum_plan += line_sum_plan
                block_sum_s1 += line_sum_s1
                block_sum_s2 += line_sum_s2
                block_sum_s3 += line_sum_s3
                block_sum_total += line_sum_total
            
            return (block_sum_plan, block_sum_s1, block_sum_s2, block_sum_s3, block_sum_total)

        # 1. Main Lines
        m_plan, m_s1, m_s2, m_s3, m_total = write_block(main_df)
        
        # GRAND TOTAL ROW (Main Only)
        worksheet.merge_range(current_row, 0, current_row, 2, "GRAND TOTAL", grand_total_format)
        worksheet.write_number(current_row, 3, m_plan, grand_total_format)
        worksheet.write(current_row, 4, "", grand_total_format)
        worksheet.write(current_row, 5, "", grand_total_format)
        worksheet.write_number(current_row, 6, m_s1, grand_total_format)
        worksheet.write(current_row, 7, "", grand_total_format)
        worksheet.write_number(current_row, 8, m_s2, grand_total_format)
        worksheet.write(current_row, 9, "", grand_total_format)
        worksheet.write_number(current_row, 10, m_s3, grand_total_format)
        worksheet.write(current_row, 11, "", grand_total_format)
        worksheet.write_number(current_row, 12, m_total, grand_total_format)
        worksheet.write(current_row, 13, "", grand_total_format)
        current_row += 1
        
        # 2. Offline Lines (KS, MIBA)
        if not offline_df.empty:
            o_plan, o_s1, o_s2, o_s3, o_total = write_block(offline_df)
            
            # KS & MIBA Total
            worksheet.merge_range(current_row, 0, current_row, 2, "KS & MIBA total", grand_total_format)
            worksheet.write_number(current_row, 3, o_plan, grand_total_format)
            worksheet.write(current_row, 4, "", grand_total_format)
            worksheet.write(current_row, 5, "", grand_total_format)
            worksheet.write_number(current_row, 6, o_s1, grand_total_format)
            worksheet.write(current_row, 7, "", grand_total_format)
            worksheet.write_number(current_row, 8, o_s2, grand_total_format)
            worksheet.write(current_row, 9, "", grand_total_format)
            worksheet.write_number(current_row, 10, o_s3, grand_total_format)
            worksheet.write(current_row, 11, "", grand_total_format)
            worksheet.write_number(current_row, 12, o_total, grand_total_format)
            worksheet.write(current_row, 13, "", grand_total_format)
        
        # --- Formatting Adjustments ---
        worksheet.set_column('A:A', 15) # Line
        worksheet.set_column('B:B', 25) # Part
        worksheet.set_column('C:C', 35) # Desc
        worksheet.set_column('D:L', 10) # Numbers
        
    return buffer

uploaded_file = st.file_uploader("Upload Plan Excel", type=['xlsx', 'xls'])

# Date Picker
plan_date = st.date_input("Select Plan Date", date.today())

if uploaded_file:
    try:
        df = pd.read_excel(uploaded_file)
        st.success("File uploaded.")
        
        result_df, error = run_scheduler(df)
        
        if error:
            st.error(error)
        else:
            # FILTER: Remove Zero Production
            result_df = result_df[result_df['Total Plan Qty'] > 0].copy()
            
            st.markdown("### 📋 Scheduled Output")
            st.dataframe(result_df, width="stretch")
            
            st.markdown("### 📊 Shift Utilization (Units)")
            if not result_df.empty:
                chart_data = result_df.groupby('Line Name')[['Shift 1 Plan', 'Shift 2 Plan', 'Shift 3 Plan']].sum()
                st.bar_chart(chart_data)
            
            # Generate Formatted Excel
            excel_buffer = create_production_excel(result_df, plan_date.strftime("%d-%b-%Y"))
                
            st.download_button(
                label="📥 Download Production Plan",
                data=excel_buffer.getvalue(),
                file_name=f"KSPG_Production_Plan_{plan_date}.xlsx",
                mime="application/vnd.ms-excel"
            )
            
    except Exception as e:
        st.error(f"Error: {e}")

else:
    # Template
    st.markdown("---")
    st.markdown("### 📥 Input Template")
    
    # "Sr. No.", "Line Name", "Part Number", "Part Description", "Total Plan Qty", "Major Setup", "Minor Setup"
    template_data = {
        'Sr. No.': [1, 2, 3],
        'Line Name': ['Arjun-1', 'Arjun-1', 'Arjun-1'],
        'Part Number': ['Q.679.010.0.00', 'Q.679.020.0.00', 'Q.221.334.1.00'],
        'Part Description': ['M&M D35 3.5L MAIN BRG UPPER, STD, 652N', 'M&M D35 3.5L MAIN BRG LOWER, STD, 662N', 'M&M PJO B/E BRG STD'],
        'Total Plan Qty': [4200, 1138, 6118],
        'Major Setup': ['', 1, 1],
        'Minor Setup': ['', '', '']
    }
    template_df = pd.DataFrame(template_data)
    
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
        template_df.to_excel(writer, index=False, sheet_name='InputPlan')
        
    st.download_button(
        label="📄 Download Input Template",
        data=buffer.getvalue(),
        file_name="Planning_Template.xlsx",
        mime="application/vnd.ms-excel"
    )

# --- Actuals Tracking ---
st.markdown("---")
st.markdown("### 📈 Actuals Tracking Dashboard")
st.markdown("Upload a completed Production Plan Excel file (with 'Actual' columns filled out) to compare Performance vs Plan.")
actuals_file = st.file_uploader("Upload Completed Plan (with Actuals)", type=['xlsx', 'xls'], key='actuals_uploader')

if actuals_file:
    try:
        # The generated Excel has 2 rows of headers before data
        act_df = pd.read_excel(actuals_file, skiprows=2)
        
        # Clean data to find valid Rows
        act_df['Total Plan Qty'] = pd.to_numeric(act_df.get('Total Plan Qty'), errors='coerce')
        act_df['Actual Achievment'] = pd.to_numeric(act_df.get('Actual Achievment', act_df.get('Actual Achievement')), errors='coerce')
        
        valid_data = act_df.dropna(subset=['Total Plan Qty', 'Actual Achievment'])
        
        if not valid_data.empty:
            summary = valid_data.groupby('Line Name')[['Total Plan Qty', 'Actual Achievment']].sum()
            
            st.markdown("#### Plan vs Actuals (Total Units)")
            st.bar_chart(summary)
            
            total_plan = summary['Total Plan Qty'].sum()
            total_actual = summary['Actual Achievment'].sum()
            achievement_pct = (total_actual / total_plan * 100) if total_plan > 0 else 0
            
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Planned", f"{total_plan:,.0f}")
            c2.metric("Total Achieved", f"{total_actual:,.0f}")
            c3.metric("Overall Achievement %", f"{achievement_pct:.1f}%")
        else:
            st.warning("No valid actuals data found. Ensure the 'Actual Achievment' column is filled with numbers for your lines.")
    except Exception as e:
        st.error(f"Could not process actuals file: {e}")

