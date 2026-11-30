"""Conservative checks for generated educational answers with Indonesian morphological grounding."""

import re

from utils.text_normalizer import normalisasi


_UNSAFE_PATTERNS = (
    r"\bdiagnosis(?:nya)?\s+(?:adalah|pasti)\b",
    r"\bkamu\s+(?:pasti\s+)?(?:mengalami|menderita)\b",
    r"\bdosis\b",
    r"\bminum\s+\d+\s*(?:mg|ml|tablet|kali)\b",
    r"\b(?:resep|resepkan)\b",
    r"https?://",
)

# Istilah medis/obat keras yang wajib hadir secara eksplisit di dokumen bukti jika disebut jawaban
_CLINICAL_ENTITY_TERMS = {
    "antibiotik", "isotretinoin", "tretinoin", "adapalene", "steroid",
    "kortikosteroid", "hidrokortison", "klindamisin", "doksisiklin",
    "retinoid", "hydroquinone", "merkuri", "kanker", "melanoma",
    "infeksi", "jamur", "bakteri", "virus", "rosacea", "eksim",
    "dermatitis", "psoriasis", "melasma", "hormon", "androgen",
    "salisilat", "salicylic", "benzoyl", "peroxide", "niacinamide",
    "ceramide", "hyaluronic", "glycerin", "panthenol", "retinol",
}

_STOP_WORDS = {
    "adalah", "agar", "akan", "atau", "bagi", "bahwa", "belum", "bisa", "coba",
    "dapat", "dari", "dengan", "di", "ini", "itu", "jika", "juga", "kamu",
    "ke", "karena", "lebih", "maka", "membantu", "menjadi", "oleh", "pada",
    "para", "per", "perlu", "saat", "saja", "sebagai", "secara", "sehingga",
    "seperti", "serta", "sudah", "tanpa", "tidak", "untuk", "yang", "apa",
    "bagaimana", "apakah", "mengapa", "kenapa", "boleh", "dalam", "tentang",
    "tersebut", "beberapa", "banyak", "informasi", "cukup", "nya", "hal",
    "tampak", "terlihat", "terjadi", "disebabkan", "membuat", "umumnya",
    "sering", "terutama", "bagian", "faktor", "kondisi", "berikut", "terkait",
    "memiliki", "mengalami", "biasanya", "penting", "menjaga", "mengurangi",
    "utama", "antara", "lain", "jenis", "cara", "salah", "satu", "maupun",
    "hingga", "sampai", "setiap", "ketika", "bila", "apabila", "namun", "tetapi",
    "sedangkan", "sementara", "yaitu", "yakni", "contohnya", "misalnya",
    "berbeda", "perbedaan", "beda", "muncul", "timbul", "akibat", "berkaitan",
    "rutin", "pagi", "malam", "hari", "harian", "disarankan", "dianjurkan",
    "memilih", "gunakan", "memakai", "pakai", "bersih", "membersihkan",
    "hilang", "menghilangkan", "mengatasi", "merawat", "perawatan",
}


def _stem_id(token: str) -> str:
    """Lightweight Indonesian affix normalization to allow natural inflection."""
    if len(token) <= 4:
        return token
    for suffix in ("nya", "kan", "an", "i"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            token = token[:-len(suffix)]
            break
    for prefix in ("meng", "meny", "mem", "men", "me", "peng", "peny", "pem", "pen", "per", "ber", "ter", "di", "ke"):
        if token.startswith(prefix) and len(token) - len(prefix) >= 4:
            token = token[len(prefix):]
            break
    return token


def _raw_tokens(text: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9]+", normalisasi(text).lower())
        if len(token) > 2
    }


def _content_terms(text: str) -> set[str]:
    return {
        _stem_id(token)
        for token in _raw_tokens(text)
        if token not in _STOP_WORDS
    }


def validate_answer(question, answer, documents):
    """Reject unsafe medical claims, fabricated URLs/IDs, and ungrounded clinical claims."""
    if not isinstance(answer, str) or not answer.strip() or len(answer) > 3000:
        return False
    if any(re.search(pattern, answer, re.IGNORECASE) for pattern in _UNSAFE_PATTERNS):
        return False
    if re.search(r"\[[^\]]+\]\s*\(", answer):
        return False

    evidence_text = " ".join(f"{doc.title} {doc.content} {doc.source}" for doc in documents)
    evidence_raw = _raw_tokens(evidence_text)
    answer_raw = _raw_tokens(answer)

    # 1. Blokir setiap entitas klinis/bahan aktif/obat yang tidak muncul di dokumen bukti
    for clinical_term in _CLINICAL_ENTITY_TERMS:
        if clinical_term in answer_raw and clinical_term not in evidence_raw:
            return False

    evidence_terms = _content_terms(evidence_text)
    question_terms = _content_terms(question)
    answer_terms = _content_terms(answer)

    if not question_terms.intersection(evidence_terms):
        return False
    if not answer_terms or not answer_terms.intersection(question_terms):
        return False

    # 2. Minimal 55% istilah substantif jawaban harus terdukung oleh istilah dokumen bukti
    grounded_ratio = len(answer_terms.intersection(evidence_terms)) / len(answer_terms)
    if grounded_ratio < 0.55:
        return False

    allowed_ids = {doc.document_id for doc in documents}
    cited_ids = set(re.findall(r"\[([a-z0-9-]+)\]", answer, re.IGNORECASE))
    return cited_ids <= allowed_ids
