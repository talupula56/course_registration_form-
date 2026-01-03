from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import Table, TableStyle

# ---------------------------------------------------------
# FIXED: split_text MUST be defined BEFORE generate_payment_receipt
# ---------------------------------------------------------
def split_text(text, max_chars=100):
    """
    Helper to wrap text into lines of approximately max_chars.
    """
    words = text.split()
    lines = []
    current = []

    for word in words:
        tentative = " ".join(current + [word])
        if len(tentative) <= max_chars:
            current.append(word)
        else:
            lines.append(" ".join(current))
            current = [word]

    if current:
        lines.append(" ".join(current))

    return lines


def generate_payment_receipt(
        output_path,

        header_image_path=r"C:\Users\TALUPULA RAHUL\Downloads\registration form\static\securxpertslogo.png",


        # -------- Invoice Header (DYNAMIC) --------
        date_str=None,          # payment_date as string
        receipt_no=None,        # auto: INV-YYYYMMDD-ID
        payment_id=None,        # Razorpay payment ID
        utr_number=None,        # Razorpay order ID

        # -------- Student Details (DYNAMIC) --------
        student_name=None,
        student_email=None,
        student_mobile=None,

        # -------- Course Details (DYNAMIC) --------
        course_name=None,
        course_model=None,
        amount_rs=None,
        gst_percent=18.0,
        payment_mode="RAZORPAY",

        # -------- Payment Summary (DYNAMIC) --------
        amount_paid=None,
        remaining_balance=0.00,
        reminder_date=None,      # payment timestamp

        # -------- Footer --------
        contact_email="info@SecurXperts.com",
        contact_phone="+91 7993256679",
):
    """
    PROFESSIONAL SECURXPERT INVOICE / PAYMENT RECEIPT (A4)
    Layout dimensions NOT modified.
    """

    width, height = A4
    c = canvas.Canvas(output_path, pagesize=A4)

    # ------------------------------
    # 1. Header – Company Image
    # ------------------------------
    img_width = 210 * mm
    img_height = 80 * mm
    img_x = 0 * mm
    img_y = height - 70 * mm

    try:
        c.drawImage(
            header_image_path,
            img_x,
            img_y,
            img_width,
            img_height,
            preserveAspectRatio=True,
            mask="auto",
        )
    except Exception:
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(colors.red)
        c.drawString(15 * mm, height - 35 * mm, "[Header image missing]")
        c.setFillColor(colors.black)

    # ------------------------------
    # 2. Title
    # ------------------------------
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(width / 2.0, height - 60 * mm, "INVOICE/PAYMENT RECEIPT")

    c.setStrokeColor(colors.black)
    c.line(15 * mm, height - 63 * mm, width - 15 * mm, height - 63 * mm)

    # ------------------------------
    # 3. Invoice Meta Details
    # ------------------------------
    c.setFont("Helvetica", 10)

    left_x = 15 * mm
    right_x = 120 * mm
    y_top_details = height - 70 * mm

    c.drawString(left_x, y_top_details, f"Invoice Date: {date_str}")
    c.drawString(right_x, y_top_details, f"Invoice No: {receipt_no}")

    c.drawString(left_x, y_top_details - 8 * mm, f"Payment ID: {payment_id}")
    c.drawString(right_x, y_top_details - 8 * mm, f"Order ID: {utr_number}")

    # ------------------------------
    # 4. Student Information
    # ------------------------------
    y_student_title = y_top_details - 18 * mm

    c.setFont("Helvetica-Bold", 11)
    c.drawString(left_x, y_student_title, "Student / Customer Information:")
    c.line(left_x, y_student_title - 0.5 * mm, left_x + 60 * mm, y_student_title - 0.5 * mm)

    c.setFont("Helvetica", 10)
    y = y_student_title - 10 * mm
    c.drawString(left_x, y, f"Name: {student_name}")
    y -= 7 * mm
    c.drawString(left_x, y, f"Email: {student_email}")
    y -= 7 * mm
    c.drawString(left_x, y, f"Mobile: {student_mobile}")

    # ------------------------------
    # 5. Course Details Table
    # ------------------------------
    y_course_title = y - 8 * mm

    c.setFont("Helvetica-Bold", 11)
    c.drawString(left_x, y_course_title, "Course & Fee Details:")
    c.line(left_x, y_course_title - 1 * mm, left_x + 40 * mm, y_course_title - 1 * mm)

    gst_amount = amount_rs * gst_percent / 100.0
    total_amount = amount_rs + gst_amount

    table_data = [
        ["Course ID", "Course Name", "Fee (Rs)", f"GST ({gst_percent:.0f}%)", "Total Fee", "Payment Mode"],
        [
            course_model,
            course_name,
            f"Rs {amount_rs:,.2f}",
            f"Rs {gst_amount:,.2f}",
            f"Rs {total_amount:,.2f}",
            payment_mode.upper(),
        ],
    ]

    table_col_widths = [20 * mm, 32 * mm, 30 * mm, 30 * mm, 35 * mm, 30 * mm]
    table = Table(table_data, colWidths=table_col_widths)

    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),

                # ✅ Header styling
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),

                # ✅ DATA ROW → CENTER ALIGN ALL VALUES
                ("ALIGN", (0, 1), (-1, -1), "CENTER"),

                # ✅ Vertical centering inside cells
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),

                # ✅ Borders
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.black),
            ]
        )
    )

    table_x = left_x
    table_y = y_course_title - 19 * mm
    w, h = table.wrapOn(c, width - 2 * left_x, 100 * mm)
    table.drawOn(c, table_x, table_y)

    # ------------------------------
    # 6. Payment Summary
    # ------------------------------
    summary_y = table_y - 10 * mm
    c.setFont("Helvetica", 10)

    c.drawString(left_x, summary_y, f"Amount Paid: Rs {total_amount:,.2f}")
    c.drawString(left_x, summary_y - 7 * mm, f"Payment Date/Time: {reminder_date}")

    # ------------------------------
    # 7. Acknowledgement
    # ------------------------------
    ack_y = summary_y - 17 * mm

    c.setFont("Helvetica", 10)

    ack_text = (
        f"Received with thanks from {student_name.upper()}, a sum of Rs{int(amount_paid):,} "
        f"towards the course fee for {course_name.upper()} under SecurXpert Technologies "
        f"on {reminder_date}. This invoice is issued automatically upon successful payment."
    )

    text_obj = c.beginText()
    text_obj.setTextOrigin(left_x, ack_y)
    text_obj.setFont("Helvetica", 10)
    for line in split_text(ack_text, 110):
        text_obj.textLine(line)
    c.drawText(text_obj)

    # ------------------------------
    # 8. Terms & Conditions
    # ------------------------------
    terms_y_start = ack_y - 22 * mm

    c.setFont("Helvetica-Bold", 11)
    heading = "Terms & Conditions:"
    c.drawString(left_x, terms_y_start, heading)

    text_width = c.stringWidth(heading, "Helvetica-Bold", 11)
    c.line(left_x, terms_y_start - 1.5 * mm, left_x + text_width, terms_y_start - 1.5 * mm)

    c.setFont("Helvetica", 9)

    terms = [
        "1. All fees paid are non-refundable in any circumstances.",
        "2. Fees cannot be transferred to any other student or course.",
        "3. Batch schedules will be announced by the institute.",
        "4. Students must maintain minimum attendance requirements.",
        "5. Certificate will be issued only after successful completion.",
        "6. By completing the payment, the student agrees to all terms.",
    ]

    y_terms = terms_y_start - 8 * mm
    text_obj = c.beginText()
    text_obj.setTextOrigin(left_x, y_terms)
    text_obj.setFont("Helvetica", 9)

    for para in terms:
        for line in split_text(para, 115):
            text_obj.textLine(line)
        text_obj.textLine("")

    c.drawText(text_obj)

    # ------------------------------
    # 9. Footer
    # ------------------------------
    footer_y = 0.1 * mm
    c.setFont("Helvetica", 9)
    c.line(15 * mm, footer_y + 49 * mm, width - 45 * mm, footer_y + 49 * mm)

    footer_text = f"{contact_email} | {contact_phone}"
    c.drawCentredString(width / 2.0, footer_y + 120, footer_text)

    c.showPage()
    c.save()
    print(f"PDF Generated Successfully: {output_path}")
