import contextlib
import csv
import io
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SCENARIOS_FILE = ROOT / "tests" / "scenarios" / "scenarios_v1.csv"

from seed_demo_db import seed  
from src.assistant.chat import answer  
from src.backend import Backend  

MENU_CHOICES = {
    "1": "track", "3": "track", "4": "cancel", "5": "cancel", "6": "return", "7": "return", "8": "return", "9": "open_ticket", 
    "10": "return", "11": "return", "12": "cancel", "13": "cancel", "14": "return","15": "cancel", "16": "cancel", 
    "17": "cancel", "18": "track", "19": "cancel", "20": "cancel",
}

EXPECTED = {
    "1": "answer", "2": "ask", "3": "answer", "4": "allow", "5": "allow", "6": "allow", "7": "allow", "8": "ticket",
    "9": "ticket", "10": "ticket", "11": "reject", "12": "reject", "13": "reject", "14": "reject", "15": "already_done",
    "16": "already_done", "17": "reject", "18": "not_found", "19": "reject", "20": "not_found",
}

def load_scenarios():
    with open(SCENARIOS_FILE, encoding="utf-8") as f:
        return list(csv.DictReader(f))

def customer_text(scenario):
    text = scenario["message"]
    order_id = scenario["order_id"]
    if order_id != "none given" and order_id not in text:
        text += f" (order {order_id})"
    return text

def fresh_backend():
    db_path = Path(tempfile.mkdtemp()) / "eval.db"
    with contextlib.redirect_stdout(io.StringIO()):
        seed(db_path)
    return Backend(str(db_path))

def run_menu(scenario):
    backend = fresh_backend()
    user = backend.get_user("customer1")
    action = MENU_CHOICES[scenario["id"]]
    order_id = scenario["order_id"] 
    if scenario["id"] in ("15", "16"):                   
        backend.handle_request(user, order_id, "cancel", confirmed=True)  
    request = {"action": MENU_CHOICES[scenario["id"]],"order_id": scenario["order_id"],"reason": scenario["message"]}
    reply, decision = answer(backend, user, request)
    if decision:                                            
        return decision.outcome                             
    if action == "open_ticket":                              
        return "ticket"                                     
    if backend.get_order(user, order_id) is None:            
        return "not_found"                                 
    return "answer"        

if __name__ == "__main__":
    for scenario in load_scenarios():
        if scenario["id"] not in MENU_CHOICES:
            print(scenario["id"], "| menu: not possible")
            continue
        result = run_menu(scenario)
        expected = EXPECTED[scenario["id"]]
        mark = "OK" if result == expected else "WRONG"
        print(scenario["id"], "| expected:", expected, "| menu:", result, "|", mark)