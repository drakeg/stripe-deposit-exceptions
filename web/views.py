import base64, csv, io, tempfile
from pathlib import Path
from datetime import date
from collections import Counter
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse, Http404
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.db import connection, transaction, IntegrityError, DatabaseError
from jinja2 import Environment, FileSystemLoader, select_autoescape
from reconcile import reconcile, branding, safe, InputError
from .models import Client, OwnerSetup
from .forms import InitialOwnerForm
from django.contrib.auth import get_user_model, login
from django.contrib.auth.views import LoginView
from django.views.decorators.http import require_http_methods

class PrivateResponses:
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        if request.path == "/admin/login/":
            try:
                if setup_required():
                    response = redirect("setup")
                    response["Cache-Control"] = "no-store"
                    return response
            except DatabaseError:
                response = render(request, "setup_unavailable.html", status=503)
                response["Cache-Control"] = "no-store"
                return response
        response = self.get_response(request)
        if not request.path.startswith("/static/"):
            response["Cache-Control"] = "no-store"
        return response

def setup_required():
    return not (OwnerSetup.objects.filter(pk=1).exists() or
                get_user_model().objects.filter(is_superuser=True).exists())

class FirstRunLoginView(LoginView):
    def dispatch(self, request, *args, **kwargs):
        try:
            if setup_required():
                return redirect("setup")
        except DatabaseError:
            return render(request, "setup_unavailable.html", status=503)
        return super().dispatch(request, *args, **kwargs)

@require_http_methods(["GET", "POST"])
def setup(request):
    try:
        if not setup_required():
            return redirect("login")
        form = InitialOwnerForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            try:
                with transaction.atomic():
                    OwnerSetup.objects.create(pk=1)
                    if get_user_model().objects.filter(is_superuser=True).exists():
                        raise IntegrityError("Setup already closed")
                    owner = form.save(commit=False)
                    owner.is_staff = owner.is_superuser = True
                    owner.save()
            except IntegrityError:
                if not setup_required():
                    return redirect("login")
                raise
            login(request, owner, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("admin:index")
        return render(request, "setup.html", {"form": form})
    except DatabaseError:
        return render(request, "setup_unavailable.html", status=503)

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
    try:
        client_id = int(request.POST.get("client", ""))
    except ValueError:
        raise Http404 from None
    client = get_object_or_404(clients(request.user),pk=client_id)
    try:
        uploads = [request.FILES[k] for k in ("stripe","bank")]
        if sum(f.size for f in uploads) > 3*1024*1024:
            raise InputError("Combined CSV size exceeds 3 MiB")
        config = dict(client.configuration)
        config.pop("logo",None)
        config["firm_name"] = config.get("firm_name") or client.name
        config.update(bank_start=request.POST["bank_start"],bank_end=request.POST["bank_end"])
        close = date.fromisoformat(request.POST["close"])
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            paths = [root / "stripe.csv", root / "bank.csv"]
            for upload, path in zip(uploads, paths):
                with path.open("wb") as out:
                    for chunk in upload.chunks():
                        out.write(chunk)
            results = reconcile(*paths, config, close)
            counts = Counter(r["status"] for r in results)
            env = Environment(loader=FileSystemLoader(Path(__file__).resolve().parent.parent),
                              autoescape=select_autoescape(default=True))
            report = env.get_template("report.html.j2").render(
                results=results, close=close, config=config,
                brand=branding(config, root), counts=counts)
            stream = io.StringIO()
            fields = ["payout", "date", "amount", "status", "reason", "window", "stripe_rows", "bank_evidence"]
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows({k:safe(v) for k,v in r.items()} for r in results if r["status"] != "Matched")
            # Downloads live only in the returned browser document. No server-side result retention.
            encode = lambda value: base64.b64encode(value.encode("utf-8")).decode("ascii")
            if len(report.encode("utf-8")) + len(stream.getvalue().encode("utf-8")) > 1024 * 1024:
                raise InputError("Report exceeds the interactive review size limit; use the offline CLI.")
            statuses = [(status, counts[status]) for status in ("Ambiguous", "Review", "Pending", "Late match", "Matched")]
            return render(request, "review.html", {
                "client": client, "close": close, "results": results, "statuses": statuses,
                "report_data": encode(report), "csv_data": encode(stream.getvalue()),
            })
    except InputError as exc:
        message=str(exc)
    except Exception:
        message="Unable to process the exports. Check the client mapping, dates and CSV formats."
    return render(request,"home.html",{"clients":clients(request.user),"error":message},status=400)

