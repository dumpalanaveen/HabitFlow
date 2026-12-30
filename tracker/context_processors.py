from .services.planning import profile_for


def preferences(request):
    if not request.user.is_authenticated:
        return {"theme": "system"}
    return {"theme": profile_for(request.user).theme}
