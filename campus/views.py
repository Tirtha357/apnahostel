# Create your views here.
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render

from .models import HostelDocument


@login_required
def campus_documents(request):
    selected_category = request.GET.get("category", "").strip().upper()
    search_query = request.GET.get("q", "").strip()

    documents = HostelDocument.objects.filter(is_published=True)

    valid_categories = {choice for choice, _ in HostelDocument.Category.choices}
    if selected_category in valid_categories:
        documents = documents.filter(category=selected_category)
    else:
        selected_category = ""

    if search_query:
        documents = documents.filter(
            Q(title__icontains=search_query) | Q(description__icontains=search_query)
        )

    return render(
        request,
        "campus/documents.html",
        {
            "documents": documents,
            "categories": HostelDocument.Category.choices,
            "selected_category": selected_category,
            "search_query": search_query,
        },
    )