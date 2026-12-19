"""Generate synthetic payroll CSVs — no real PII. Fixed fake names + generated ids."""
import os
import random

HEADER = "employee_id,full_name,pay_period,gross_pay,total_deductions,net_pay,currency"
NAMES = ["Alex Doe", "Sam Roe", "Jordan Lee", "Casey Kim", "Riley Fox", "Morgan Tan"]


def valid_rows(n=10, seed=1):
    random.seed(seed)
    out = []
    for i in range(n):
        gross = random.randint(3000, 9000)
        deductions = round(gross * 0.30, 2)
        net = round(gross - deductions, 2)
        name = random.choice(NAMES)
        out.append(f"E{i:03d},{name},2026-01-31,{gross}.00,{deductions},{net},USD")
    return out


def write_all(directory):
    os.makedirs(directory, exist_ok=True)
    files = {
        "happy.csv": "\n".join([HEADER, *valid_rows()]) + "\n",
        "malformed.csv": "\n".join([HEADER, *valid_rows(3),
                                    "E999,Bad Row,2026-01-31,NaN,1.00,1.00,USD"]) + "\n",
        "empty.csv": HEADER + "\n",
        "garbage.csv": "not,a,payroll\nx,y,z\n",
    }
    for name, content in files.items():
        with open(os.path.join(directory, name), "w", encoding="utf-8") as fh:
            fh.write(content)
    return list(files)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    print("wrote:", write_all(here))
