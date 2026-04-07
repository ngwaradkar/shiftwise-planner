# ShiftWise Production Planner

A high-fidelity Streamlit application for production scheduling and planning. 

## 🚀 Features
- **Waterfall Scheduling Logic**: Automatically consumes shift capacity across 12 numerical production lines and one Autoline.
- **Dynamic Configuration**: Adjustable line rates (parts/min) and shift capacities directly in the UI.
- **Excel Integration**: Download standardized input templates and upload completed plans for performance tracking.
- **Professional Analytics**: Real-time visualization of plan vs. actual performance.
- **Smart Sorting**: Arjun lines are sorted numerically (1-12) for intuitive management.

## 🛠️ Tech Stack
- **Dashboard**: Streamlit
- **Data Engineering**: Pandas, OpenPyXL, XlsxWriter
- **Deployment**: Streamlit Cloud

## 📋 Installation & Local Setup

1. **Clone the repository**:
   ```bash
   git clone https://github.com/<your-username>/shiftwise-planner.git
   cd shiftwise-planner
   ```

2. **Create a virtual environment**:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the app**:
   ```bash
   streamlit run app.py
   ```

## 📥 How to Use
1. **Prepare Data**: Download the standardized template from the app.
2. **Configure**: Set your line rates and shift minutes in the sidebar.
3. **Plan**: Upload your data to generate a date-wise production schedule.
4. **Track**: Upload actual production data to monitor performance.

---
*Built with ❤️ for Production Excellence.*
