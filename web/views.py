import csv, io, json, tempfile
from pathlib import Path
from datetime import date
from collections import Counter
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_POST
from django.db import connection
from jinja2 import Environment, FileSystemLoader, select_autoescape
from reconcile import reconcile, branding, safe, InputError
from .models import Client

class PrivateResponses:
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        response = self.get_response(request)
        if not request.path.startswith("/static/"):
            response["Cache-Control"] = "no-store"
        return response

def clients(user):
    return Client.objects.all() if user.is_superuser else Client.objects.filter(members=user)

def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status":"ok"})
    except Exception:
        return JsonResponse({"status":"database unavailable"},status=503)

@login_required
def home(request):
    return render(request,"home.html",{"clients":clients(request.user)})

@login_required
@require_POST
def run(request):
    client = get_object_or_404(clients(request.user),pk=request.POST.get("client"))
    try:
        uploads = [request.FILES[k] for k in ("stripe","bank")]
        if sum(f.size for f in uploads) > 3*1024*1024:
            raise InputError("Combined CSV size exceeds 3 MiB")
        config = dict(client.configuration)
        config.pop("logo",None)
        config["firm_name"] = config.get("firm_name") or client.name
        config.update(bank_start=request.POST["bank_start"],bank_end=request.POST["bank_end"])
        close = date.fromisoformat(request.POST["close"])
        if request.POST.get("format") not in ("html","csv"):
            raise InputError("Choose HTML or CSV")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            paths=[root/"stripe.csv", root/"bank.csv"]
            for upload,path in zip(uploads,paths):
                with path.open("wb") as out:
                    for chunk in upload.chunks():
                        out.write(chunk)
            results=reconcile(*paths,config,close)
            if request.POST["format"]=="csv":
                stream=io.StringIO()
                fields=["payout","date","amount","status","reason","window","stripe_rows","bank_evidence"]
                writer=csv.DictWriter(stream,fieldnames=fields)
                writer.writeheader()
                writer.writerows({k:safe(v) for k,v in r.items()} for r in results if r["status"]!="Matched")
                response=HttpResponse(stream.getvalue(),content_type="text/csv; charset=utf-8")
                response["Content-Disposition"]='attachment; filename="exceptions.csv"'
            else:
                env=Environment(loader=FileSystemLoader(Path(__file__).resolve().parent.parent),autoescape=select_autoescape(default=True))
                content=env.get_template("report.html.j2").render(results=results,close=close,config=config,brand=branding(config,root),counts=Counter(r["status"] for r in results))
                response=HttpResponse(content,content_type="text/html; charset=utf-8")
                response["Content-Disposition"]='attachment; filename="report.html"'
            return response
    except InputError as exc:
        message=str(exc)
    except Exception:
        message="Unable to process the exports. Check the client mapping, dates and CSV formats."
    return render(request,"home.html",{"clients":clients(request.user),"error":message},status=400)

