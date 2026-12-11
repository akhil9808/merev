from core.kernel.service_container import ServiceContainer
from core.kernel.bootstrap.service_registration import register_services

container = ServiceContainer()

register_services(container)

print()

print("Registered Services")
print("-------------------")

summary = container.summary()

for service in summary["registered_services"]:
    print(service)

print()

repository = container.get("repository_service")

assert repository is not None

print("RepositoryService resolved successfully.")

report = repository.analyze()

print()

print("Files scanned :", report.statistics.files_scanned)
print("Duplicates    :", len(report.duplicates))
print("Health score  :", report.health_score)