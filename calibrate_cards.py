from calibrate import sample
import json
from pathlib import Path

initial = 1797225942071971000
bought = 1797225997821812000
cards = []
for i, name in enumerate(["coin", "ferryman", "ferryman", "bison"]):
    x = [392,473,554,635][i]
    box = (x,281,x+65,344)
    refs = {name: sample(initial,[box])[0]}
    if i == 1:
        refs["empty"] = sample(1797226659073664000,[box])[0]
        refs["confirm"] = sample(1797226600566666000,[box])[0]
    if i == 2:
        refs["empty"] = sample(1797227446123502000,[box])[0]
        refs["confirm"] = sample(1797227417787504000,[box])[0]
    if i == 3:
        refs["empty"] = sample(bought,[box])[0]
        refs["confirm"] = sample(1797225969225538000,[box])[0]
    cards.append((box,{k:[v] for k,v in refs.items()}))
gold = {n:sample(t,[(754,260,764,269)]) for n,t in {"7":1797227895906281000,"0":1797227446123502000,"6":initial,"4":bought,"2":1797226659073664000}.items()}
board = {}
def add(label,stamp,boxes):
    board[label] = list(zip(boxes,sample(stamp,boxes)))

add("aim",1797226819292939000,[(273,100,302,125),(723,283,783,332),(340,145,380,190)])
add("bench",1797226815472762000,[(520,206,568,248),(299,92,329,126),(246,146,289,176)])
add("ready",1797227616626569000,[(331,157,363,185),(300,93,329,126),(335,118,363,153),(730,50,780,64),(373,10,428,22)])
add("zero",1797227446123502000,[(646,219,790,241),(338,273,370,283)])
add("name",initial,[(569,333,606,343)])
add("bright",1797227895906281000,[(488,333,525,343)])
Path("cards.json").write_text(json.dumps(dict(cards=cards,gold=gold,board=board)))
