from django import forms
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from apps.ai.services import ChatError, reply


class ChatForm(forms.Form):
    question = forms.CharField(
        label="Сообщение", max_length=1000, widget=forms.Textarea(attrs={"rows": 3})
    )


@login_required
@require_http_methods(["GET", "POST"])
def chat_page(request):
    history = request.session.get("chat_history", [])
    form = ChatForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            request.session["chat_history"] = reply(history, form.cleaned_data["question"])
        except ChatError as exc:
            form.add_error(None, str(exc))
        else:
            return redirect("web:chat")
    return render(request, "web/chat.html", {"history": history, "form": form})


@login_required
@require_POST
def clear_chat(request):
    request.session.pop("chat_history", None)
    return redirect("web:chat")
