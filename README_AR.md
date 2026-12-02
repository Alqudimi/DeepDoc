<div dir="rtl">

# DeepDoc

[![CI](https://github.com/Alqudimi/DeepDoc/actions/workflows/ci.yml/badge.svg)](https://github.com/Alqudimi/DeepDoc/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/Alqudimi/DeepDoc/blob/main/LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/Alqudimi/DeepDoc?style=social)](https://github.com/Alqudimi/DeepDoc/stargazers)
[![GitHub issues](https://img.shields.io/github/issues/Alqudimi/DeepDoc)](https://github.com/Alqudimi/DeepDoc/issues)

**مولّد توثيق محلي مدعوم بالذكاء الاصطناعي (Ollama + LangChain)**

AI-powered local documentation generator (Ollama + LangChain + LangGraph)

> بناء وصيانة [Abdulaziz Mohammed Alqudimi](https://github.com/Alqudimi) — Alqudimi Technology · abodx1234freey@gmail.com

---

## جدول المحتويات

- [نظرة عامة](#نظرة-عامة)
- [الميزات الرئيسية](#الميزات-الرئيسية)
- [كيف يعمل](#كيف-يعمل)
- [البدء السريع](#البدء-السريع)
  - [المتطلبات](#المتطلبات)
  - [التثبيت](#التثبيت)
  - [الاستخدام](#الاستخدام)
- [بنية المشروع](#بنية-المشروع)
- [التوثيق](#التوثيق)
- [المساهمة](#المساهمة)
- [الأمان](#الأمان)
- [الترخيص](#الترخيص)
- [الدعم](#الدعم)

## نظرة عامة

DeepDoc: local AI documentation generator — produce Markdown docs, API references, architecture overviews, interactive examples, and SEO-optimized READMEs for Python, JavaScript, Java, and C++ using Ollama, LangChain, and LangGraph.

**DeepDoc** أحد مشاريع مجموعة [Alqudimi](https://github.com/Alqudimi?tab=repositories) — ذكاء اصطناعي، معالجة لغة عربية، أدوات مطورين، وهندسة قائمة على الأدلة. هذا المستودع يخدم مجال **devtools** وهو من نوع **cli**.

**التقنيات المستخدمة:** Python 3.11+ · Ollama · LangChain · LangGraph · FastAPI

## الميزات الرئيسية

- توليد توثيق Markdown ومراجع API ونظرات معمارية
- دعم Python وJavaScript وJava وC++
- محلي بالكامل عبر Ollama — الكود لا يترك جهازك
- أمثلة تفاعلية وREADME مهيأ لمحركات البحث
- خدمة FastAPI مع بناء Docker متعدد المراحل

## كيف يعمل

A LangGraph pipeline parses each language with tree-sitter-style tooling, chunks definitions, and asks local Ollama models to draft docs; results merge into a Markdown tree served via FastAPI.

## البدء السريع

### المتطلبات

- بايثون 3.10 أو أحدث
- أداة pip (تأتي مع بايثون)

### التثبيت

```bash
pip install -r requirements.txt  # needs local Ollama running
```

### الاستخدام

```bash
python -m deepdoc  # CLI or: uvicorn api:app
```

## بنية المشروع

| المسار | الغرض |
|---|---|
| `src/` | Generator core (32 files) |
| `tests/` | Test suite (7 files) |
| `Dockerfile` | Multi-stage build |
| `config.yaml` | Configuration |

## التوثيق

| المستند | اللغة | الغرض |
|---|---|---|
| [README_AR.md](README_AR.md) | العربية | هذا الملف — الدليل العربي الشامل |
| [README.md](README.md) | English | Project overview in English |
| [docs/GUIDE_AR.md](docs/GUIDE_AR.md) | العربية | الدليل الكامل خطوة بخطوة |
| [docs/GUIDE.md](docs/GUIDE.md) | English | Complete step-by-step guide |
| [docs/FAQ.md](docs/FAQ.md) | عربي + English | الأسئلة الشائعة |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | عربي + English | حل المشاكل الشائعة |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | English | تصميم النظام |
| [docs/SETUP.md](docs/SETUP.md) | English | التهيئة التفصيلية |
| [CONTRIBUTING.md](CONTRIBUTING.md) | English | دليل المساهمة |
| [SECURITY.md](SECURITY.md) | English | سياسة الأمان |

## المساهمة

المساهمات مرحب بها! اقرأ [CONTRIBUTING.md](CONTRIBUTING.md) لمعرفة سير العمل والمعايير. نُقدّر بشكل خاص مساهمات التوثيق بالعربية والإنجليزية معاً.

1. اعمل Fork للمستودع
2. أنشئ فرعاً (`git checkout -b feature/amazing`)
3. ارفع تغييراتك (`git commit -m "إضافة: ميزة رائعة"`)
4. ادفع الفرع (`git push origin feature/amazing`)
5. افتح Pull Request

## الأمان

وجدت مشكلة أمنية؟ اقرأ [SECURITY.md](SECURITY.md) — أبلغ عنها بشكل خاص فقط، وليس عبر المشاكل العامة.

## الترخيص

مرخص بموجب **رخصة MIT** — راجع [LICENSE](LICENSE) للنص الكامل.

```
MIT License — Copyright (c) 2026 Abdulaziz Mohammed Alqudimi
```

## الدعم

- 📖 راجع [التوثيق](#التوثيق) و[الأسئلة الشائعة](docs/FAQ.md) أولاً
- 🐛 [افتح مشكلة](../../issues/new/choose) للأخطاء أو طلبات الميزات
- 📧 راسل المشرف: abodx1234freey@gmail.com
- ⭐ امنح المستودع نجمة إذا ساعدك

---

**[⬆ العودة للأعلى](#readme)**

صُنع بـ ❤️ بواسطة [Abdulaziz Mohammed Alqudimi](https://github.com/Alqudimi) · [Alqudimi Technology](https://github.com/Alqudimi)

</div>
