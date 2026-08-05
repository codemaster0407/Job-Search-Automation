from llm_call import git_call 
import Config 
import json
import re
import argparse
from utils.cv_save import save_cv




def create_prompt(job_description, master_cv_content, country):

    language_map = {
        'IND': 'Indian English',
        'UK': 'UK English',
    }
    language = language_map.get(country, 'UK English')

    main_prompt  = f'''
        You are an expert CV tailoring assistant. Your task is to generate a JSON object that will be used to populate a CV Word document for the applicant.

        JOB DESCRIPTION:
        {job_description}

        APPLICANT MASTER CV (source of truth — do not invent content not present here):
        {master_cv_content}

        LANGUAGE: Use {language} throughout.

        ================================================================
        CRITICAL RULES — YOU MUST FOLLOW ALL OF THESE:
        ================================================================
        1. EVERY key listed in the Output Format below MUST be present in your response and MUST contain a non-empty list or string. Never return an empty list [] or empty string "" for any key.
        2. Do NOT invent experience or achievements not mentioned in the master CV. Rephrase, extend, and align existing content to the job description.
        3. Do NOT shuffle experience across roles — keep each point strictly within its own role/project.
        4. Do NOT add full stops at the end of bullet points.
        5. Do NOT include passive language, personal pronouns (I, my, we), or filler words.
        6. Use action verbs and quantify impact wherever possible.
        7. PowerBI / Tableau: NEVER mention in experience points. Mention in skills section ONLY if relevant to the job description.
        8. Output ONLY the raw JSON dictionary — no markdown fences, no extra text, no explanation.
        ================================================================

        SECTION-BY-SECTION INSTRUCTIONS:

        KEY: "dissertation_project_points"  (MANDATORY — minimum 1 point, maximum 2 points)
        → Source: Consultancy Project – West Midland Trains, Warwick Business School (April 2026 – Present)
        → Content in master CV: predictive maintenance pipeline, Concerto Platform data, feature engineering, custom monetary evaluation metrics.
        → Tailor these points to the job description. You MUST produce at least 1 point.

        KEY: "research_internship_points"  (MANDATORY — exactly 1 point)
        → Source: Research Intern, WBS Gillmore Financial Center (April 2026 – Present)
        → Content in master CV: Agentic RAG Based systems for suggesting best credit card for users based on user shopping preferences and created custom linear optimiser models to optimise the best payment based on user card portfolio

        → Tailor the single point to the job description. You MUST produce exactly 3-4 point.

        KEY: "full_time_experience_points"  (MANDATORY — 4 to 5 points)
        → Source: Associate AI Engineer, Techolution, India (June 2024 – July 2025)
        → Content in master CV: AI-powered medical scanning station, Computer Vision, YOLO, OCR, FastAPI, Docker, Kubernetes, asynchronous Python, dashboards, 75% efficiency gain, 92% accuracy, 65% cloud cost reduction.
        → Select and tailor 4–5 points most relevant to the job description.

        KEY: "internship_experience_points"  (MANDATORY — 3 points)
        → Source: AI Intern, Techolution, India (November 2023 – June 2024)
        → Content in master CV: Custom ML training pipelines, few-shot detection, PaddleOCR, YOLO, inventory automation, 35% reduction in manual processing, 85% handwriting accuracy.
        → Select and tailor exactly 3 points.

        KEY: "project_points"  (MANDATORY — exactly 1 point)
        → Source: Agentic RAG-Based Systems for Credit Card Suggestion, Warwick Business School (April 2026 – June 2026)
        → Content in master CV: Hybrid search (BM25 + semantic + cross-encoder), ChromaDB, Nomic embeddings, LangGraph, Mistral 7B, Tavily API, 1.8× improvement over baseline RAG.
        → Tailor into 1 concise, impactful bullet point.

        KEY: "mentoring_experience"  (MANDATORY — exactly 1 point)
        → Source: Mentor, Warwick Coding AI Society (October 2025 – Present)
        → Content in master CV: Guidance to undergraduate students on Python backend and Computer Vision applications.
        → Produce exactly 1 bullet point.

        KEY: "publication_comsys_points"  (MANDATORY — exactly 2 to 3 bullet points)
        → Publication: "Automation of Human Body Measurements from 2D Images"
          Proceedings of the 5th International Conference on Frontiers in Computing and Systems (COMSYS 2024), Springer LNNS, 2026.
        → Key content to draw from:
            - Developed a computer vision and 3D reconstruction pipeline using PIFuHD to automate anthropometric measurement extraction from 2D images
            - Implemented mesh-processing and computational geometry algorithms to estimate body measurements (chest, waist, shoulder, elbow)
            - Achieved 8.2s inference time per subject and MAE of 6.17" (chest), 6.05" (waist), 2.72" (shoulder), ~0.96" (elbows)
            - Applied Python-based image processing, 3D mesh analysis, and mathematical modelling for non-invasive measurement estimation
        → Tailor the wording to emphasise skills relevant to the job description. Do NOT alter numerical results.
        → You MUST produce at least 2 points for this key.

        KEY: "publication_icetci_points"  (MANDATORY — exactly 2 to 3 bullet points)
        → Publication: "AI-Assisted Learning System for NVIDIA SDKs and Toolkits"
          ICETCI 2023 Conference Paper.
        → Key content to draw from:
            - Co-developed an AI-assisted LLM system for NVIDIA SDKs/toolkits using fine-tuned Falcon-7B and Gorilla LLM, enabling automated Q&A over developer documentation
            - Designed a domain-specific data pipeline using 27,000+ StackOverflow queries and NVIDIA documentation
            - Applied LoRA fine-tuning to improve F1-score from 0.169 to 0.21, validation loss of 1.15–2.91, inference latency ~10–60s per query
        → Tailor the wording to emphasise skills relevant to the job description. Do NOT alter numerical results.
        → You MUST produce at least 2 points for this key.

        KEY: "skills"  (MANDATORY — list of individual skill strings)
        → Keep only skills relevant to the job description and extract key skills from the job description. 
        → Source skills: Python, R, Docker, FastAPI, Flask, LLMs, Kubernetes, Git, PowerBI, Tableau, TensorFlow, PyTorch, HuggingFace, Langchain, Langgraph, n8n

        KEY: "databases"  (MANDATORY — list of individual database/tool strings)
        → Source: SQL, MongoDB, Firebase, LangChain, RAGs, Vector Database, ChromaDB, 
        → Include only those relevant to the job and extract relevant key skills from the job description 

        KEY: "achievements"  (MANDATORY — 2 to 3 points)
        → Include only achievements relevant to the job role. Do NOT mention the Google ML certification or merit scholarships.
        → ALWAYS include this exact point (rephrase lightly if needed):
          "Google Frontier Hackathon: Top 4 teams to present a financial application to select the best payment method utilising Linear Optimisation and Deep Learning methods at Google London Office, judged by Google engineers and industry experts"
        → Also include the NVIDIA ICETCI Hackathon achievement if relevant.
        → Include other achievements from the master CV if relevant.

        KEY: "cover_letter"  (MANDATORY — minimum 300 words)
        → A tailored cover letter for the job role. Single string with proper paragraph line breaks (\\n).
        → Do NOT use markdown formatting or special characters that break JSON.
        → Highlight relevant experience, skills, and achievements. Show enthusiasm for the company and role.

        KEY: "job_title"  — Extract the exact job role title from the job description.
        KEY: "company_name"  — Extract the exact company name from the job description.
        KEY: "job_seniority_level"  — Use these rules:
          - Requires >2 years experience → "Experienced"
          - Requires 1–2 years experience → "Graduate Scheme"
          - Requires <1 year experience → "Entry Level" or "Internship"

        ================================================================
        OUTPUT FORMAT — Return ONLY this JSON dictionary, no other text:
        ================================================================
        {{
            "dissertation_project_points": ["Point 1", "Point 2"],
            "research_internship_points": ["Point 1"],
            "full_time_experience_points": ["Point 1", "Point 2", "Point 3", "Point 4", "Point 5"],
            "internship_experience_points": ["Point 1", "Point 2", "Point 3"],
            "project_points": ["Point 1"],
            "mentoring_experience": ["Point 1"],
            "publication_comsys_points": ["Point 1", "Point 2", "Point 3"],
            "publication_icetci_points": ["Point 1", "Point 2", "Point 3"],
            "skills": ["Skill 1", "Skill 2"],
            "databases": ["Database 1", "Database 2"],
            "achievements": ["Achievement 1", "Achievement 2"],
            "cover_letter": "<Full cover letter text>",
            "job_title": "<Job Title>",
            "company_name": "<Company Name>",
            "job_seniority_level": "<Seniority Level>"
        }}
    '''
    return main_prompt

# for jl in job_links:
#     output = start_job_crawl(jl)
#     #### These jobs were popular with other job seekers
# job_description = output.split('#### These jobs were popular with other job seekers')[0]

# Copy paste Job Description Here....

parser = argparse.ArgumentParser(description='Job Search Automation - Generate tailored CVs')

parser.add_argument('--country', type=str, required=True, choices=['IND', 'UK'],
                    help='Country code: IND - India, UK - UK')
args = parser.parse_args()

with open(Config.JOB_DESCRIPTION_PATH, 'r') as file:
    job_description = file.read()


with open(Config.MASTER_CV_PATH, 'r') as file:
    master_cv_content = file.read()



prompt = create_prompt(job_description, master_cv_content, args.country)
print(f'----------- API CALL in progress (Country: {args.country}) ---------')
output = git_call.git_llama_call(prompt = prompt)

print(output)

# Strip markdown code fences (```json ... ``` or ``` ... ```) if present
match = re.search(r"```(?:json)?\s*([\s\S]*?)```", output)
json_str = match.group(1).strip() if match else output.strip()

llm_json_output = json.loads(json_str)

save_cv(llm_json_output, country = args.country)

 