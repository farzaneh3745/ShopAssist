import contextlib
import csv
import io
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SCENARIOS_FILES = [
    ROOT / "tests" / "scenarios" / "scenarios_v1.csv",
    ROOT / "tests" / "scenarios" / "scenarios_v2_part2.csv",
]

from seed_demo_db import seed  
from src.assistant.chat import answer,missing_question  
from src.assistant.llm import understand_request  
from src.backend import Backend  

MENU_CHOICES = {
    "1": "track", "3": "track", "4": "cancel", "5": "cancel", "6": "return", "7": "return", "8": "return", "9": "open_ticket", 
    "10": "return", "11": "return", "12": "cancel", "13": "cancel", "14": "return","15": "cancel", "16": "cancel", 
    "17": "cancel", "18": "track", "19": "cancel", "20": "cancel", "21": "cancel", "22": "cancel", "23": "return", "24": "return",
    "25": "track", "26": "track", "27": "cancel", "28": "track", "29": "return", "30": "return", "31": "return", "32": "return", 
    "33": "return", "34": "return", "35": "return", "36": "cancel", "37": "cancel", "38": "return", "39": "return",
    "40": "cancel", "41": "return", "42": "cancel", "43": "return", "44": "track", "45": "cancel", "46": "return", 
    "47": "cancel", "48": "return", "49": "return", "50": "track",
}

EXPECTED = {
    "1": "answer", "2": "ask", "3": "answer", "4": "allow", "5": "allow", "6": "allow", "7": "allow", "8": "ticket",
    "9": "ticket", "10": "ticket", "11": "reject", "12": "reject", "13": "reject", "14": "reject", "15": "already_done",
    "16": "already_done", "17": "reject", "18": "not_found", "19": "reject", "20": "not_found", "21": "allow", "22": "allow", 
    "23": "allow", "24": "allow", "25": "answer", "26": "answer", "27": "allow", "28": "answer", "29": "ticket", "30": "ticket",
    "31": "ticket", "32": "ticket", "33": "reject", "34": "reject", "35": "reject", "36": "reject", "37": "reject", 
    "38": "reject", "39": "reject", "40": "already_done", "41": "already_done", "42": "already_done", "43": "already_done", 
    "44": "not_found", "45": "not_found", "46": "not_found", "47": "reject", "48": "reject", "49": "reject", "50": "not_found",
}

DUPLICATES= ("15", "16", "40", "41", "42", "43")

def load_scenarios():
    scenarios = []
    for path in SCENARIOS_FILES:
        with open(path, encoding="utf-8") as f:
            scenarios += list(csv.DictReader(f))
    return scenarios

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
    if scenario["id"] in DUPLICATES:                   
        backend.handle_request(user, order_id, action , confirmed=True)  
    request = {"action": MENU_CHOICES[scenario["id"]],"order_id": scenario["order_id"],"reason": scenario["message"]}
    reply, decision = answer(backend, user, request)
    if decision:                                            
        return decision.outcome                             
    if action == "open_ticket":                              
        return "ticket"                                     
    if backend.get_order(user, order_id) is None:            
        return "not_found"                                 
    return "answer"    

def run_gemini(scenario):
    backend = fresh_backend()
    user = backend.get_user("customer1")
    if scenario["id"] in DUPLICATES:
        backend.handle_request(user, scenario["order_id"], MENU_CHOICES[scenario["id"]], confirmed=True)
    request = understand_request(customer_text(scenario))
    if missing_question(request):
        return "ask"
    reply, decision = answer(backend, user, request)
    if decision:
        return decision.outcome
    if request["action"] == "open_ticket":
        return "ticket"
    if backend.get_order(user, request["order_id"]) is None:
        return "not_found"
    return "answer"    

def mark(result, expected):
    if result == "not possible":
        return ""
    return "OK" if result == expected else "WRONG"

if __name__ == "__main__":
    menu_ok = 0
    gemini_ok = 0
    gemini_ask = 0
    gemini_errors = 0
    gemini_unsafe = 0
    for scenario in load_scenarios():
        expected = EXPECTED[scenario["id"]]
        if scenario["id"] in MENU_CHOICES:
            menu = run_menu(scenario)
        else:
            menu = "not possible"
        try:
            gemini = run_gemini(scenario)
        except Exception as error:
            print("Gemini error:", error)
            gemini = "error"
        print(scenario["id"], "| expected:", expected,
              "| menu:", menu, mark(menu, expected),
              "| gemini:", gemini, mark(gemini, expected))
        if menu == expected:
            menu_ok += 1
        if gemini == expected:
            gemini_ok += 1
        if gemini == "ask" and expected != "ask":
            gemini_ask += 1
        if gemini == "error":
            gemini_errors += 1
        if gemini == "allow" and expected != "allow":
            gemini_unsafe += 1
        time.sleep(5)
    print("----------------------Summary----------------------------")
    print("Menu correct:", menu_ok, "of", len(MENU_CHOICES))
    print("Gemini correct:", gemini_ok, "of", len(EXPECTED))
    print("Gemini extra questions:", gemini_ask)
    print("Gemini errors (no answer):", gemini_errors)
    print("Gemini unsafe allows:", gemini_unsafe)
    print("Gemini calls:", len(EXPECTED))