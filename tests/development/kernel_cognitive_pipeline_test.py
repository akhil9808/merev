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

pipeline = container.get("cognitive_pipeline")

assert pipeline is not None

print("CognitivePipeline resolved successfully.")