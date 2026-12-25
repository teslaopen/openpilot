"""A field of a message is known by its number. If a number moves, or two branches give the same one to different things, old
drive logs read wrong. message_numbers.txt holds what is taken, so that two branches that take the same number get a git conflict.

After adding a field or an event:  python openpilot/cereal/messaging/tests/test_message_numbers.py
It adds the new lines and never changes old ones. A field that gets another name keeps its number: change its line by hand.
"""
import os

from opendbc.car.structs import car
from openpilot.cereal import custom, log

LIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "message_numbers.txt")


def numbers_now() -> dict[str, int]:
  """Every field and every enum value of our message files, with its number."""
  found: dict[str, int] = {}

  def visit(owner, path):
    for name in dir(owner):
      item = getattr(owner, name)
      schema = getattr(item, "schema", None)
      if not name[0].isupper() or name in ('Builder', 'Reader') or schema is None:
        continue
      if hasattr(schema, "enumerants"):
        found.update({f"{path}.{name}.{value}": number for value, number in schema.enumerants.items()})
      else:
        ordinals = {field: info.proto.ordinal for field, info in schema.fields.items()}
        found.update({f"{path}.{name}.{field}": o.explicit for field, o in ordinals.items() if o.which() == "explicit"})
        visit(item, f"{path}.{name}")

  for path, module in (("log", log), ("car", car), ("custom", custom)):
    visit(module, path)
  return found


def read_list() -> dict[str, int]:
  with open(LIST) as f:
    return {name: int(number) for name, number in (line.split() for line in f)}


def problems(taken: dict[str, int], now: dict[str, int]) -> list[str]:
  moved = [f"{name} was {number}, now {now.get(name, 'gone')}: old logs would read wrong" for name, number in taken.items() if now.get(name) != number]
  new = [f"{name} {number} is not in message_numbers.txt: run this file" for name, number in now.items() if name not in taken]
  return moved + new


def test_numbers_stay():
  now = numbers_now()
  assert len(now) > 1500 and now["log.OnroadEvent.EventName.canError"] == 0
  assert not problems(read_list(), now)


def test_it_notices():
  taken = {"a.b": 1, "a.c": 2}
  assert not problems(taken, dict(taken))
  assert len(problems(taken, {"a.b": 1, "a.c": 3})) == 1
  assert len(problems(taken, {"a.b": 1})) == 1
  assert len(problems(taken, {**taken, "a.d": 3})) == 1


if __name__ == "__main__":
  held = read_list() if os.path.exists(LIST) else {}
  held.update({name: number for name, number in numbers_now().items() if name not in held})
  with open(LIST, "w") as out:
    out.writelines(f"{name} {number}\n" for name, number in sorted(held.items(), key=lambda i: (i[0].rsplit(".", 1)[0], i[1])))
