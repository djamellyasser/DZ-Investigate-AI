# Extraction and article chunking

PyMuPDF extracts by physical page. The corpus retains the original extracted page text, normalized search text, block bounds, extraction method and quality flag. Gazettes retain physical and printed pagination. A reviewed two-column French gazette required explicit column ordering. Unreliable glyph order or unreadable text is retained for examination and excluded from authoritative passage generation. OCR is optional. Its unreviewed output stays outside authoritative results.

The parser recognizes French and Arabic article markers, numbered amendments, headings and continuations. Short articles stay together. Larger articles split on original-text boundaries with limited overlap. BGE-M3 tokenization supplies the actual budget when its model is available. A lexical fallback uses a word budget and retains its own processing version. Changing extraction or tokenizer settings produces a separately traceable processing version.

Arabic letter variants, vowel marks, Tatweel and digit forms are handled in search normalization. French search tolerates accent variations. Quoted output is unchanged extracted wording. A citation check validates the retained PDF hash and verifies each original passage fragment against the identified PDF page.
