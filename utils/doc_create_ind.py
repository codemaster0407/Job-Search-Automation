from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
def create_cv_docx_india(llm_output, file_name):
    doc = Document()

    # ---------- Global font ----------
    style = doc.styles['Normal']
    style.font.name = 'Arial'
    style.font.size = Pt(10.5)

    # ---------- Margins ----------
    section = doc.sections[0]
    section.left_margin = Pt(36)
    section.right_margin = Pt(36)
    section.top_margin = Pt(36)
    section.bottom_margin = Pt(36)

    # ---------- Helpers ----------

    def para_with_date(left_text, right_text, bold=False, size=10.5, space_before=0, space_after=6):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(space_before)
        pf.space_after = Pt(space_after)
        pf.line_spacing = 1.1
        pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE

        # Set a right-aligned tab stop at the right margin
        tab_stops = p.paragraph_format.tab_stops
        tab_stops.add_tab_stop(doc.sections[0].page_width - doc.sections[0].left_margin - doc.sections[0].right_margin,
                            WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.SPACES)

        run = p.add_run(left_text)
        run.font.name = 'Arial'
        run.font.size = Pt(size)
        run.bold = bold

        p.add_run('\t')  # This jumps to the right tab stop

        run_date = p.add_run(right_text)
        run_date.font.name = 'Arial'
        run_date.font.size = Pt(size)
        run_date.bold = bold

        return p

    def para(text, bold=False, size=10.5, align=WD_ALIGN_PARAGRAPH.LEFT,
             space_before=0, space_after=3):
        p = doc.add_paragraph()
        p.alignment = align
        pf = p.paragraph_format
        pf.left_indent = Pt(0)
        pf.first_line_indent = Pt(0)
        pf.space_before = Pt(space_before)
        pf.space_after = Pt(space_after)
        pf.line_spacing = 1.1
        pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE

        run = p.add_run(text)
        run.font.name = 'Arial'
        run.font.size = Pt(size)
        run.bold = bold
        return p

    def bullet():
        p = doc.add_paragraph(style='List Bullet')
        pf = p.paragraph_format
        pf.left_indent = Pt(12)
        pf.first_line_indent = Pt(-6)
        pf.space_after = Pt(1)
        pf.line_spacing = 1.05
        pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        return p

    def add_bottom_border(p):
        """Add a thin bottom border line under a paragraph (section heading separator)."""
        pPr = p._p.get_or_add_pPr()
        pBdr = OxmlElement('w:pBdr')
        bottom = OxmlElement('w:bottom')
        bottom.set(qn('w:val'), 'single')
        bottom.set(qn('w:sz'), '6')      # 0.75pt line
        bottom.set(qn('w:space'), '2')
        bottom.set(qn('w:color'), '000000')
        pBdr.append(bottom)
        pPr.append(pBdr)

    def add_hyperlink(paragraph, text, url, size=10.5, bold=False):
        part = paragraph.part
        r_id = part.relate_to(
            url,
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
            is_external=True
        )

        hyperlink = OxmlElement("w:hyperlink")
        hyperlink.set(qn("r:id"), r_id)

        run = OxmlElement("w:r")
        r_pr = OxmlElement("w:rPr")

        if bold:
            b_element = OxmlElement("w:b")
            r_pr.append(b_element)

        r_fonts = OxmlElement("w:rFonts")
        r_fonts.set(qn("w:ascii"), "Arial")
        r_pr.append(r_fonts)

        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), str(size * 2))
        r_pr.append(sz)

        run.append(r_pr)
        run.text = text
        hyperlink.append(run)
        paragraph._p.append(hyperlink)

    # ---------- Header ----------
    para("Chaitanya Srikanth", bold=True, size=16,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)

    contact = para("", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
    contact.add_run("E: chaitanyamu24@gmail.com | M: +91 9014688471 | ")
    add_hyperlink(contact, "https://www.linkedin.com/in/chaitanya-srikanth-769406232/", "https://www.linkedin.com/in/chaitanya-srikanth-769406232/", size=10.5)
    contact.add_run(" | ")
    # add_hyperlink(contact, "Portfolio", "https://codemaster0407.github.io/portfolio/", size=10.5)

    add_hyperlink(contact, "https://github.com/codemaster0407", "https://github.com/codemaster0407", size=10.5)
    contact.add_run(" | Hyderabad, India")

    # ---------- EDUCATION ----------
    h = para("EDUCATION", bold=True, space_before=4, space_after=5)
    add_bottom_border(h)
    para_with_date(
        "MSc in Business Analytics | Warwick Business School, UK",
        "September 2025 – Present",
        bold=True
    )
    b = bullet()
    b.add_run(
        "Modules: Business Statistics, Advanced Data Analytics, "
        "Generative AI and its applications, Analytics in Practice, Optimisation Models, Pricing Analytics"
    )

    para_with_date(
        "Bachelors in Artificial Intelligence | Mahindra University, India",
        "September 2020 – August 2024",
        bold=True
    )
    b = bullet()
    b.add_run(
        "Modules: Deep Learning, Machine Learning, Natural Language Processing"
    )
    b = bullet()
    b.add_run("GPA: 8.33 / 10")
    b = bullet()
    b.add_run(
        "Merit Scholarship for academic excellence, "
            "awarded for ranking in the top 10% of the cohort for two consecutive years (2021, 2022)"
    )

    # ---------- WORK EXPERIENCE ----------
    h = para("WORK EXPERIENCE", bold=True, space_before=4, space_after=5)
    add_bottom_border(h)

    para_with_date(
        "Research Intern | WBS Gillmore Financial Center, UK",
        "June 2026 – Present",
        bold=True
    )   
    for pt in llm_output.get("research_internship_points", []):
        b = bullet()
        b.add_run(pt)

    para_with_date(
        "Associate AI Engineer | Techolution, India",
        "June 2024 – July 2025",
        bold=True
    )   

    for pt in llm_output.get("full_time_experience_points", []):
        b = bullet()
        b.add_run(pt)

    para_with_date(
        "AI Intern | Techolution, India",
        "November 2023 – June 2024",
        bold=True
    )

    for pt in llm_output.get("internship_experience_points", []):
        b = bullet()
        b.add_run(pt)

    # ---------- PROJECTS --------------
    h = para("PROJECTS", bold=True, space_before=4, space_after=5)
    add_bottom_border(h)
    para_with_date(
        "Consultancy Project - West Midland Trains | Warwick Business School, UK",
        "June 2026 – September 2026",
        bold=True
    )   
    for pt in llm_output.get("dissertation_project_points", []):
        b = bullet()
        b.add_run(pt)
    
    # para_with_date(
    #     "RAG Systems for Credit card suggestion | Warwick Business School, UK", 
    #     "May 2026 - June 2026", 
    #     bold = True 
    # )
    # for pt in llm_output.get("project_points", []):
    #     b= bullet()
    #     b.add_run(pt)

    # ---------- SKILLS ----------
    h = para("SKILLS", bold=True, space_before=36, space_after=5)
    add_bottom_border(h)

    b = bullet()
    b.add_run("Skills: ").bold = True
    b.add_run(llm_output.get("skills") and ", ".join(llm_output["skills"]) or "")

    b = bullet()
    b.add_run("Databases: ").bold = True
    b.add_run(llm_output.get("databases") and ", ".join(llm_output["databases"]) or "")
    b = bullet()
    b.add_run("Cloud: ").bold = True
    b.add_run("AWS, Google Cloud Platform")

    h = para("ACHIEVEMENTS AND CERTIFICATIONS", bold=True, space_before=4, space_after=5)
    add_bottom_border(h)
    ach_points = llm_output.get('achievements', None)

    b = bullet()
    b.add_run("Certification: ").bold = True
    add_hyperlink(
        b,
        "Google Cloud Certified Professional Machine Learning Engineer",
        "https://www.credly.com/badges/b9a3e1c2-30ea-4b33-8f3b-0755dbe17d5e/linked_in_profile",
        bold=True
    )

    if not ach_points:
        b = bullet()
        b.add_run(
            "Winner – 180 Degrees Consulting Warwick CIC × Enactus Warwick Consulting Case Competition (University of Warwick) "
            "Developed a profitable, exit-ready growth and cost-optimisation strategy for a Series C $75M CCUS company, anchoring expansion in the Netherlands"
        )
        b = bullet()
        b.add_run(
            "3rd Place – NVIDIA ICETCI Hackathon (2023) – Out of 30 teams across India; "
            "published a research paper in ICETCI 2023 on data extraction, "
            "pre-processing and ensemble training of LLMs"
        )

        b = bullet()
    else:
        for x in ach_points:
            b = bullet()
            if ":" in x:
                parts = x.split(":", 1)
                b.add_run(parts[0] + ":").bold = True
                b.add_run(parts[1])
            else:
                b.add_run(x)

    # ---------- RESEARCH PUBLICATIONS ----------
    publication_comsys_points = llm_output.get("publication_comsys_points", [])
    publication_icetci_points = llm_output.get("publication_icetci_points", [])

    if publication_comsys_points or publication_icetci_points:
        h = para("RESEARCH PUBLICATIONS", bold=True, space_before=4, space_after=5)
        add_bottom_border(h)

        if publication_comsys_points:
            para_with_date(
                "Automation of Human Body Measurements from 2D Images | COMSYS 2024, Springer LNNS",
                "",
                bold=True
            )
            for pt in publication_comsys_points:
                b = bullet()
                b.add_run(pt)

        if publication_icetci_points:
            para_with_date(
                "AI-Assisted Learning System for NVIDIA SDKs and Toolkits | ICETCI 2023",
                "",
                bold=True
            )
            for pt in publication_icetci_points:
                b = bullet()
                b.add_run(pt)


    # ---------- Save ----------
    doc.save(file_name)


def create_cover_letter_docx(cover_letter_text, file_name):
    doc = Document()

    # ---------- Global font ----------
    style = doc.styles['Normal']
    style.font.name = 'Arial'
    style.font.size = Pt(10.5)

    # ---------- Margins ----------
    section = doc.sections[0]
    section.left_margin = Pt(36)
    section.right_margin = Pt(36)
    section.top_margin = Pt(36)
    section.bottom_margin = Pt(36)

    # ---------- Cover Letter Content ----------
    paragraphs = cover_letter_text.split('\n')
    for para_text in paragraphs:
        p = doc.add_paragraph(para_text)
        pf = p.paragraph_format
        pf.space_after = Pt(6)
        pf.line_spacing = 1.15
        pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE

    # ---------- Save ----------
    doc.save(file_name)