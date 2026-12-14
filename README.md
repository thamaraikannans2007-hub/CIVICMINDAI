<div align="center">

# 🏛️ Civic Mind AI

### Intelligent Civic Complaint Management & Resolution Verification

**Report. Analyze. Assign. Resolve. Verify.**

An AI-powered civic technology platform that transforms how citizens report public infrastructure problems and how government departments manage, prioritize, and verify their resolution.

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-5.0-092E20?style=for-the-badge&logo=django&logoColor=white)](https://www.djangoproject.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Machine Learning](https://img.shields.io/badge/Machine%20Learning-Scikit--Learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white)](https://scikit-learn.org/)

**Two Portals. One Platform. Transparent Civic Governance.**

</div>

---

## 🌍 Overview

Traditional civic complaint systems often suffer from delayed responses, inefficient department allocation, duplicate complaints, poor prioritization, and a lack of transparency regarding completed work.

**Civic Mind AI** addresses these challenges through an intelligent complaint management ecosystem powered by Machine Learning, Computer Vision, and automated workflows.

Citizens can report issues through a dedicated portal, while government officers manage complaints through an independent administrative portal.

The platform uses trained ML models to classify complaints, generate summaries, recommend departments, predict urgency, and identify potential duplicates.

Its Computer Vision module analyzes before-and-after photographs to assess whether reported work appears to have been completed.

> **Our core principle:** A complaint should not be marked resolved merely because an officer says the work is complete. Resolution must be supported by evidence and authorized human approval.

---

## ✨ Key Features

### 👤 1. Citizen Portal
- Secure citizen registration and authentication.
- Submit complaints with descriptions, locations, and photographs.
- AI-powered complaint categorization.
- Real-time complaint tracking.
- View department assignments and status updates.
- Receive notifications about complaint progress.
- Submit satisfaction feedback.
- Request reopening of unresolved complaints.

### 🏢 2. Government Admin Portal

Designed for officers, department administrators, and Super Administrators.

- Centralized complaint management dashboard.
- Department-specific complaint allocation.
- Officer management and workload monitoring.
- Manual and AI-assisted complaint assignment.
- Complaint investigation and resolution management.
- Before-and-after evidence submission.
- Resolution verification and approval workflow.
- Department performance analytics.
- Immutable administrative audit logs.

### 🧠 3. AI-Powered Complaint Intelligence

The platform incorporates multiple independently trained ML components.

| AI Module | Technology | Purpose |
|---|---|---|
| Complaint Classification | TF-IDF + Linear SVM | Identify complaint categories |
| Department Routing | TF-IDF + ML Classifier | Recommend the appropriate department |
| Priority Prediction | TF-IDF + Engineered Features | Estimate complaint urgency |
| Complaint Summarization | Extractive TextRank | Generate concise summaries |
| Duplicate Detection | TF-IDF / SVD Embeddings | Identify similar complaints |
| Image Verification | OpenCV + Logistic Regression | Assess resolution evidence |

### 📸 4. AI-Based Resolution Verification

One of the platform's central capabilities.

The system compares the original complaint photographs with the photographs submitted by government officers after completing the work.

**Verification pipeline:**

1. Image preprocessing and EXIF orientation correction.
2. Illumination normalization using CLAHE.
3. Feature extraction using ORB.
4. Geometric alignment using RANSAC homography.
5. Image similarity analysis using SSIM.
6. Colour histogram correlation.
7. Scene-change and debris-related feature analysis.
8. Logistic Regression-based probability estimation.
9. Verification decision and explanation generation.

The system produces a verification assessment:

| Result | Meaning |
|---|---|
| VERIFIED_RESOLVED | Evidence meets the highest verification threshold |
| REQUIRES_REVIEW | Additional human assessment is required |
| NOT_RESOLVED | Evidence does not support successful completion |
| UNASSESSABLE | Image quality or scene differences prevent reliable assessment |

**Important:** AI does not independently close complaints. Authorized officers must review and approve the resolution.

### 🔔 5. Real-Time Notifications

- Complaint status updates.
- Department assignment notifications.
- Officer investigation updates.
- Resolution submission alerts.
- Verification and approval notifications.
- Citizen feedback notifications.

Implemented using Django Channels and WebSockets.

### 📊 6. Government Analytics Dashboard

Provides administrative insights through SQL-powered aggregation.

- Total complaints and resolution statistics.
- Department-wise performance.
- Complaint category distribution.
- Priority-level distribution.
- Monthly complaint trends.
- Officer workload analysis.
- Geographic complaint distribution.
- Image verification statistics.

---

## 🏗️ System Architecture

```mermaid
flowchart TB
    A[Citizens] --> B[Citizen Portal]
    C[Government Officers] --> D[Admin Portal]

    B --> E[React Frontend]
    D --> E

    E --> F[Django REST Framework API]

    F --> G[Authentication & Authorization]
    F --> H[Complaint Management]
    F --> I[Assignment & Routing]
    F --> J[Notification Service]

    H --> K[AI Intelligence Engine]
    K --> L[Classification]
    K --> M[Priority Prediction]
    K --> N[Summarization]
    K --> O[Duplicate Detection]

    H --> P[Image Verification Engine]
    P --> Q[OpenCV Processing]
    Q --> R[Verification Model]

    G --> S[(Database)]
    H --> S
    I --> S
    J --> T[WebSockets]
    K --> S
    P --> S

    S --> U[Analytics Dashboard]
```

### Complaint Lifecycle

```mermaid
flowchart TD
    A[Citizen Reports Issue] --> B[Complaint Registration]
    B --> C[AI Analysis]
    C --> D[Category Classification]
    D --> E[Department Recommendation]
    E --> F[Priority Prediction]
    F --> G[Duplicate Detection]
    G --> H[Officer Assignment]
    H --> I[Investigation]
    I --> J[Resolution Evidence Upload]
    J --> K[Computer Vision Verification]
    K --> L{Verification Result}
    L -->|High Confidence| M[Authorized Officer Approval]
    L -->|Requires Review| N[Human Review]
    L -->|Not Resolved| O[Further Work Required]
    N --> M
    M --> P[Citizen Notification]
    P --> Q[Citizen Feedback]
    Q --> R[Complaint Closure or Reopening]
```

---

## 🧠 Machine Learning Performance

All machine learning artifacts are trained and persisted within the repository.

### Current Model Evaluation

| Model | Algorithm | Accuracy | Macro F1 |
|---|---|---:|---:|
| Category Classifier | Linear SVM | 1.00 | 1.00 |
| Department Classifier | TF-IDF + ML | 1.00 | 1.00 |
| Priority Classifier | TF-IDF + Engineered Features | 0.50 | 0.48 |

### Image Verification Model

| Metric | Score |
|---|---:|
| Accuracy | 0.76 |
| ROC-AUC | 0.81 |
| Brier Score | 0.24 |

### Model Evaluation Transparency

These metrics should not be interpreted as guaranteed real-world performance.

- Category and department evaluation uses a limited holdout dataset with vocabulary overlap.
- Priority prediction currently has limited labelled training examples.
- Image verification calibration uses procedurally generated synthetic image pairs.
- Real-world validation is required before production deployment.

**The objective is to improve model reliability using real-world, labelled civic complaint data.**

---

## 🛠️ Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 18, TypeScript, Vite |
| Styling | Tailwind CSS |
| Data Visualization | Recharts |
| Backend | Python, Django 5, Django REST Framework |
| Real-Time Communication | Django Channels, WebSockets |
| Authentication | JWT, Refresh Token Rotation |
| Machine Learning | Scikit-learn, TF-IDF, Linear SVM, Logistic Regression |
| Computer Vision | OpenCV, ORB, RANSAC, SSIM |
| Embeddings | TF-IDF, TruncatedSVD |
| Database | SQLite / PostgreSQL |
| Vector Search | pgvector |
| API Communication | REST API |
| Testing | Django Test Framework, HTTP E2E Tests |

---

## 📁 Project Structure

```text
CiviMind/
│
├── backend/
│   ├── config/
│   ├── core/
│   ├── accounts/
│   ├── citizens/
│   ├── officers/
│   ├── departments/
│   ├── complaints/
│   ├── assignments/
│   ├── ai_services/
│   ├── image_verification/
│   ├── notifications/
│   ├── analytics/
│   ├── audit_logs/
│   ├── manage.py
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── lib/
│   │   ├── components/
│   │   └── pages/
│   ├── public/
│   └── package.json
│
├── scripts/
│   ├── environment_check.py
│   ├── ai_smoke_test.py
│   └── e2e_check.py
│
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- npm
- Git

### 1. Clone the Repository

```bash
git clone YOUR_REPOSITORY_URL
cd CiviMind
```

### 2. Backend Setup

```bash
cd backend

python -m venv .venv
```

Activate the environment:

**Windows**
```bash
.venv\Scripts\activate
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure environment variables:

```bash
copy .env.example .env
```

Run migrations:

```bash
python manage.py migrate
```

Train the AI models:

```bash
python manage.py train_ai_models
```

Load demo data:

```bash
python manage.py seed_demo
```

Start the backend:

```bash
python manage.py runserver 8000
```

Backend:

`http://127.0.0.1:8000/`

API:

`http://127.0.0.1:8000/api/`

Health Check:

`http://127.0.0.1:8000/api/health/`

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend

npm install

npm run dev
```

Frontend:

`http://localhost:5173/`

Build for production:

```bash
npm run build
```

---

## 🔐 Authentication & Security

Civic Mind AI implements role-based access control and separate authentication flows.

| Role | Access |
|---|---|
| Citizen | Own complaints, tracking, feedback |
| Officer | Assigned department complaints |
| Department Admin | Department management |
| Super Admin | Platform-wide administration |

Security features:

- JWT access and refresh tokens.
- Refresh token rotation and blacklisting.
- Separate citizen and officer login endpoints.
- Role-based permissions.
- Department-level data isolation.
- Secure image upload validation.
- API throttling.
- Append-only audit logs.
- Environment-based production security configuration.

---

## 🔌 API Overview

The backend exposes RESTful endpoints grouped by functionality.

| Module | Endpoint |
|---|---|
| Authentication | `/api/auth/` |
| Complaints | `/api/complaints/` |
| AI Services | `/api/ai/` |
| Image Verification | `/api/verification/` |
| Notifications | `/api/notifications/` |
| Departments | `/api/departments/` |
| Officers | `/api/officers/` |
| Assignments | `/api/assignments/` |
| Analytics | `/api/analytics/` |
| Health | `/api/health/` |

All API responses follow a consistent envelope:

```json
{
  "success": true,
  "data": {},
  "meta": {}
}
```

---

## 🧪 Testing

Run the backend test suite:

```bash
python manage.py test
```

Run the end-to-end HTTP test:

```bash
python ../scripts/e2e_check.py
```

The project currently includes 46 backend tests.

---

## ⚠️ Current Limitations & Future Improvements

Civic Mind AI is an evolving project. Several areas require further development and real-world validation.

- Expand the priority classifier's labelled dataset.
- Calibrate image verification using real civic infrastructure photographs.
- Improve category classification with diverse real-world complaint descriptions.
- Integrate multilingual complaint submission.
- Expand geographic intelligence and GIS visualization.
- Introduce stronger duplicate detection using real complaint histories.
- Integrate government department workflows.
- Improve accessibility for citizens with limited digital literacy.

---

## 🔮 Future Roadmap

- [ ] Multilingual complaint submission.
- [ ] Voice-based complaint registration.
- [ ] Advanced geospatial complaint clustering.
- [ ] Real-world image verification dataset.
- [ ] Improved urgency prediction.
- [ ] Government workflow integrations.
- [ ] Mobile application.
- [ ] Public transparency and accountability reports.

---

## 🎯 Vision

We believe civic infrastructure management should be transparent, accountable, and evidence-driven.

Civic Mind AI aims to bridge the gap between citizens and government departments by combining machine learning, computer vision, and intelligent workflow automation.

**Not just complaint registration. A smarter approach to civic accountability.**

---

<div align="center">

### 🏛️ Civic Mind AI

**Building Smarter, More Accountable Communities.**

*AI for Citizens. Intelligence for Governance.*

</div>
