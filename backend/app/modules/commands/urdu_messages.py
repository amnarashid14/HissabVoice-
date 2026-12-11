# ruff: noqa: E501
"""Urdu-first clarification messages.

Services raise clarification questions in English (easy to log, test and grep). Before a
question reaches the vendor it is turned into an Urdu-script line followed by the English
original, so the screen and the spoken reply are in Urdu while staff can still read the
English. Questions that already contain Urdu script are left as they are.
"""

from __future__ import annotations

import re
from collections.abc import Callable

_ARABIC_SCRIPT = re.compile(r"[؀-ۿ]")

_UNITS_UR = {
    "piece": "عدد",
    "packet": "پیکٹ",
    "box": "ڈبہ",
    "kg": "کلو",
    "gram": "گرام",
    "litre": "لیٹر",
    "ml": "ملی لیٹر",
    "dozen": "درجن",
}


def _u(unit: str) -> str:
    return _UNITS_UR.get(unit.strip().strip("'").lower(), unit)


Rule = tuple[re.Pattern[str], Callable[[re.Match[str]], str]]


def _rule(pattern: str, build: Callable[[re.Match[str]], str]) -> Rule:
    return re.compile(pattern, re.IGNORECASE | re.DOTALL), build


_RULES: list[Rule] = [
    _rule(r"^Archived products cannot receive sales", lambda m: "آرکائیو شدہ پروڈکٹ پر فروخت درج نہیں ہو سکتی۔"),
    _rule(
        r"^This product is tracked in (\S+); confirm its unit",
        lambda m: f"یہ پروڈکٹ {_u(m[1])} میں درج ہے؛ اکائی کی تصدیق کریں۔",
    ),
    _rule(
        r"^Set a selling price for (.+?) before recording a sale",
        lambda m: "فروخت درج کرنے سے پہلے اس پروڈکٹ کی قیمتِ فروخت مقرر کریں۔",
    ),
    _rule(
        r"^Only (\S+) (\S+) are (?:currently )?available",
        lambda m: f"صرف {m[1]} {_u(m[2])} دستیاب ہیں۔",
    ),
    _rule(r"^Which product would you like", lambda m: "آپ کس پروڈکٹ کے بارے میں بات کر رہے ہیں؟"),
    _rule(
        r"^Multiple products match '(.+?)': (.+?)\. Which one",
        lambda m: f"'{m[1]}' سے کئی پروڈکٹس ملتی ہیں: {m[2]}۔ آپ کی مراد کون سی ہے؟",
    ),
    _rule(
        r"^'(.+?)' does not exist yet\. What quantity",
        lambda m: f"'{m[1]}' ابھی فہرست میں نہیں ہے۔ ابتدائی مقدار کتنی رکھیں؟",
    ),
    _rule(
        r"^'(.+?)' (?:does not exist in|is not in) your product list\. Please specify a valid unit",
        lambda m: f"'{m[1]}' آپ کی فہرست میں نہیں ہے۔ درست اکائی بتائیں (عدد، پیکٹ، ڈبہ، کلو، گرام، لیٹر، ملی لیٹر، درجن)۔",
    ),
    _rule(
        r"^'(.+?)' (?:does not exist in|is not in) your product list",
        lambda m: f"'{m[1]}' آپ کی پروڈکٹ فہرست میں موجود نہیں ہے۔",
    ),
    _rule(r"^Please provide a valid positive quantity", lambda m: "براہِ کرم درست مثبت مقدار بتائیں۔"),
    _rule(
        r"^What Urdu display name should I save for (.+?)\?",
        lambda m: f"{m[1]} کا اردو نام کیا محفوظ کروں؟",
    ),
    _rule(
        r"^What English display name should I save for (.+?)\?",
        lambda m: f"{m[1]} کا انگریزی نام کیا محفوظ کروں؟",
    ),
    _rule(
        r"^What is the selling price per (\S+) for (.+?)\?",
        lambda m: f"{m[2]} کی فی {_u(m[1])} قیمتِ فروخت کیا ہے؟",
    ),
    _rule(
        r"^What is the per-(\S+) cost for (.+?)\?",
        lambda m: f"{m[2]} کی فی {_u(m[1])} خریداری قیمت کیا ہے؟",
    ),
    _rule(
        r"^What is the cost per (\S+) for (?:this restock|the added stock)",
        lambda m: f"اس نئے مال کی فی {_u(m[1])} خریداری قیمت کیا ہے؟",
    ),
    _rule(
        r"^'(.+?)' is currently inactive",
        lambda m: f"'{m[1]}' اس وقت غیر فعال ہے، اس میں تبدیلی نہیں ہو سکتی۔",
    ),
    _rule(
        r"^Which detail should I change",
        lambda m: "کون سی تفصیل بدلوں: نام، زمرہ، قیمتِ فروخت، یا کم اسٹاک کی حد؟",
    ),
    _rule(
        r"^Please specify the quantity",
        lambda m: "براہِ کرم مقدار بتائیں۔",
    ),
    _rule(
        r"^Why is this stock changing",
        lambda m: "اسٹاک کیوں بدل رہا ہے: اندراج کی غلطی، گھریلو استعمال، خراب، میعاد ختم، گنتی کی درستگی، یا کوئی اور وجہ؟",
    ),
    _rule(
        r"^For a customer sale, say how many units",
        lambda m: "گاہک کو فروخت کے لیے بتائیں کتنی مقدار بکی، تاکہ فروخت درج ہو سکے۔",
    ),
    _rule(
        r"^Choose a reason for reducing",
        lambda m: "اسٹاک کم کرنے کی وجہ منتخب کریں، یا اسے فروخت کے طور پر درج کریں۔",
    ),
    _rule(
        r"^Please add a short note for the other",
        lambda m: "\"دیگر\" وجہ کے لیے مختصر نوٹ لکھیں۔",
    ),
    _rule(
        r"^A sale must reduce stock",
        lambda m: "فروخت سے اسٹاک کم ہونا چاہیے۔ مقدار چیک کریں یا \"فروخت نہیں\" منتخب کریں۔",
    ),
    _rule(r"^Quantity must be greater than zero", lambda m: "مقدار صفر سے زیادہ ہونی چاہیے۔"),
    _rule(r"^Target stock cannot be negative", lambda m: "اسٹاک منفی نہیں ہو سکتا۔"),
    _rule(
        r"^Please confirm the unit for (.+?) \(configured unit: (\S+?)\)",
        lambda m: f"{m[1]} کی اکائی کی تصدیق کریں (درج اکائی: {_u(m[2])})۔",
    ),
    _rule(
        r"^'(.+?)' is tracked in '(\S+?)', not '(\S+?)'",
        lambda m: f"'{m[1]}' {_u(m[2])} میں درج ہے، {_u(m[3])} میں نہیں۔ مقدار درج اکائی میں بتائیں۔",
    ),
    _rule(
        r"^How many (\S+) should be taken off the sale",
        lambda m: f"فروخت میں سے کتنے {_u(m[1])} کم کرنے ہیں؟",
    ),
    _rule(
        r"^No recorded sale of (.+?) has at least (\S+) (\S+?)\.",
        lambda m: f"{m[1]} کی کوئی فروخت کم از کم {m[2]} {_u(m[3])} کی درج نہیں ہے۔",
    ),
    _rule(
        r"^Confirm whether you want to list this product or set its opening stock",
        lambda m: "تصدیق کریں: کیا یہ پروڈکٹ فہرست میں شامل کرنی ہے یا اس کا ابتدائی اسٹاک لکھنا ہے؟",
    ),
    _rule(
        r"^Please confirm the product name and unit",
        lambda m: "محفوظ کرنے سے پہلے پروڈکٹ کا نام اور اکائی کی تصدیق کریں۔",
    ),
    _rule(
        r"^Please provide both Urdu and English product names",
        lambda m: "پروڈکٹ کا اردو اور انگریزی نام اور قیمتِ فروخت بتائیں۔",
    ),
    _rule(
        r"^Please say or type an inventory command",
        lambda m: "براہِ کرم اسٹاک یا فروخت سے متعلق بات بولیں یا لکھیں۔",
    ),
    _rule(
        r"^Please specify which product",
        lambda m: "براہِ کرم بتائیں کون سی پروڈکٹ؟",
    ),
    _rule(
        r"^Opening stock must be zero or a positive",
        lambda m: "ابتدائی اسٹاک صفر یا اس سے زیادہ ہونا چاہیے۔",
    ),
    _rule(
        r"^Please provide the purchase cost per unit for the opening stock",
        lambda m: "ابتدائی اسٹاک کی فی اکائی خریداری قیمت بتائیں۔",
    ),
    _rule(
        r"^This command cannot be executed automatically",
        lambda m: "یہ کام خودکار طریقے سے نہیں ہو سکتا۔",
    ),
    _rule(
        r"mentions both adding and removing stock",
        lambda m: "آپ نے اسٹاک بڑھانے اور کم کرنے دونوں کا ذکر کیا ہے۔ بتائیں کون سا کام کرنا ہے؟",
    ),
    _rule(
        r"^I could not understand the inventory action",
        lambda m: "بات سمجھ نہیں آئی۔ بتائیں اسٹاک بڑھانا، کم کرنا، درست کرنا یا چیک کرنا ہے؟",
    ),
    _rule(
        r"^Which product's stock would you like to check",
        lambda m: "کس پروڈکٹ کا اسٹاک چیک کرنا ہے؟",
    ),
    _rule(
        r"^Could you please clarify the product, quantity, or unit",
        lambda m: "براہِ کرم پروڈکٹ، مقدار یا اکائی واضح کریں۔",
    ),
]

GENERIC_URDU = "مزید وضاحت درکار ہے۔"


def has_urdu(text: str) -> bool:
    return bool(_ARABIC_SCRIPT.search(text))


def to_urdu(message: str) -> str | None:
    """Urdu rendering of a known English clarification, or None if no rule matches."""
    cleaned = message.strip()
    for pattern, build in _RULES:
        match = pattern.search(cleaned)
        if match:
            return build(match)
    return None


def bilingual(message: str) -> str:
    """Urdu line first, English original second. Urdu-script input is returned unchanged."""
    if not message or has_urdu(message):
        return message
    urdu = to_urdu(message) or GENERIC_URDU
    return f"{urdu}\n{message}"


def urdu_line(message: str | None) -> str | None:
    """The Urdu part of a clarification, for the spoken/Urdu reply."""
    if not message:
        return None
    if not has_urdu(message):
        return to_urdu(message) or GENERIC_URDU
    first = message.split("\n", 1)[0].strip()
    return first if has_urdu(first) else message
