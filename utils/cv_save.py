import os 
from utils.doc_create import create_cv_docx , create_cover_letter_docx
from utils.doc_create_ind import create_cv_docx_india
import json 
from utils import docx_2_pdf
from utils.job_tracker import log_application
    
def save_cv(json_output, country = 'IND'):
    # Create new directory for the job if it doesn't exist
    company_name = json_output.get("company_name", "Unnamed_Job").replace(" ", "_").replace("/", "_")
    job_dir = os.path.join('jobs_csv', company_name)


    if not os.path.exists(job_dir):
        os.mkdir(job_dir)

    file_name = f"Chaitanya Srikanth CV"
    file_name = os.path.join(job_dir, f"{file_name}.docx")
    cv_file_name = os.path.join(job_dir, f"Chaitanya Srikanth - Cover Letter.docx")
    if country == 'IND': 
        create_cv_docx_india(json_output, file_name) 
    else:
        create_cv_docx(json_output, file_name)
        
    create_cover_letter_docx(json_output.get("cover_letter", ""), cv_file_name)

   
    docx_2_pdf.docx_to_pdf(file_name, job_dir)
    docx_2_pdf.docx_to_pdf(cv_file_name, job_dir)

    print(f"✅ CV saved to {file_name}")

    with open(os.path.join(job_dir, 'job_metadata.json'), 'w') as f:
        json.dump(json_output, f, indent=4)



    
    print(f'JSON Dumped to {os.path.join(job_dir, "job_metadata.json")}')

    # Log the application to the tracker CSV
    company_name_raw = json_output.get('company_name', 'Unknown Company')
    job_title = json_output.get('job_title', 'Unknown Role')
    log_application(company_name=company_name_raw, role=job_title)

    # os.remove(file_name)
    # os.remove(cv_file_name)


    return file_name 