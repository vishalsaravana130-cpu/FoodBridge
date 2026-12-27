from django.shortcuts import render

def home(request):
    return render(request, 'core/home.html')

# Create your views here.
from django.shortcuts import render


def home(request):
    return render(request, "core/home.html")


def about(request):
    return render(request, "core/about.html")
