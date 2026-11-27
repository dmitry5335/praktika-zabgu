def portal_context(request):
    u = getattr(request, "user", None)
    is_student = bool(u and u.is_authenticated and hasattr(u, "student"))
    is_company = bool(u and u.is_authenticated and hasattr(u, "company_supervisor"))
    return {"is_student": is_student, "is_company": is_company}
