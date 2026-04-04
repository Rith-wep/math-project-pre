To build a comprehensive math assistant platform for Cambodian students (Grades 7-12). The app allows students to browse math formulas and get step-by-step explanations in the Khmer language. The goal is an Advanced/Production-Ready architecture with Simple/Clean code implementation.

🛠 Tech Stack (MERN)
Frontend: React.js + Tailwind CSS (Responsive, Mobile-first UI).

Backend: Node.js + Express (RESTful API).

Database: MongoDB (Flexible schema for formulas and user data).

Math Rendering: KaTeX (Fastest LaTeX rendering for web).

AI Integration: Google Gemini API (For Khmer-language math problem solving).

🚀 Core Features
1. Smart Formula Library
Categorization: Grouped by Grade (7-12) and Subject (Algebra, Geometry, Calculus).

Search: Instant search using Khmer keywords (e.g., "ដេរីវេ").

LaTeX Display: High-quality mathematical notation using KaTeX.

2. AI Math Explainer
Step-by-Step Logic: Instead of just providing an answer, the AI explains "How" and "Why" using Khmer pedagogical terms.

Context Awareness: The AI is prompted to act as a friendly Cambodian tutor.

3. Production-Ready Infrastructure
PWA (Progressive Web App): Add to Home Screen support and offline caching for formulas.

Security: JWT-based authentication and environment variable protection.

Scalability: Clean folder structure separating Concerns (Models, Controllers, Routes).

📂 Data Structure (Example)
JSON
{
  "title_kh": "Quadratic Formula",
  "category": "Algebra",
  "grade": 10,
  "latex_content": "x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}",
  "description_kh": "រូបមន្តសម្រាប់ដោះស្រាយសមីការដឺក្រេទី ២"
}
🤖 Coding Standards for AI/Codex
When generating code for this project, follow these rules:

Modularity: Use small, reusable React components.

Khmer Unicode: Ensure all UI strings are in Khmer using standard Unicode fonts (e.g., Hanuman, Kantumruy Pro).

Simplicity: Favor readability over "clever" one-liners. Use async/await for asynchronous logic.

Documentation: Every function must have a brief comment explaining its purpose.