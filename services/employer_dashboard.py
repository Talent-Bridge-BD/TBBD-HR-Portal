from repositories.employer_dashboard import EmployerDashboardRepository
from services.authorization import (
    AuthorizationContext,
    has_any_role,
    require_organization_access,
)


class EmployerDashboardService:
    def __init__(self, repository: EmployerDashboardRepository):
        self.repository = repository

    def get_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
        organization_id: str | None,
    ):
        if not has_any_role(
            context,
            {"Employer", "Employer Manager", "HR Manager", "Administrator"},
        ):
            raise PermissionError("Required employer portal role")

        if context.is_global_administrator:
            return self.repository.get_global_dashboard(
                context=context,
                employer_name=employer_name,
            )

        organization_id = str(organization_id or "").strip()
        if not organization_id:
            raise PermissionError("A selected organization is required")

        require_organization_access(context, organization_id)

        if (
            has_any_role(context, {"Employer"})
            and not has_any_role(
                context,
                {"Employer Manager", "HR Manager", "Administrator"},
            )
        ):
            return self.repository.get_restricted_dashboard(
                context=context,
                employer_name=employer_name,
                organization_id=organization_id,
            )

        return self.repository.get_dashboard(
            context=context,
            employer_name=employer_name,
            organization_id=organization_id,
        )
