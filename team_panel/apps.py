from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig

class TeamPanelConfig(AppConfig):
    name = "team_panel"
    verbose_name = "Painel da equipe"

class SuperadminConfig(AdminConfig):
    default_site = "team_panel.admin_site.SuperadminSite"
