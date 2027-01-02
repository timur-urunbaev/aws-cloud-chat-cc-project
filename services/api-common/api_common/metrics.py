"""CloudWatch metrics. Names and dimensions: specs/005-aws-platform/contracts/env.md."""

import os

from aws_embedded_metrics.logger.metrics_logger_factory import create_metrics_logger


async def emit(metrics: dict[str, tuple[float, str]], *dimension_sets: dict[str, str]) -> None:
    """Writes `metrics` ({name: (value, unit)}) once for each set of dimensions.

    `environment` is added to every set. Without sets it is the only dimension.
    """
    environment = {"environment": os.environ.get("ENVIRONMENT", "local")}
    logger = create_metrics_logger()
    logger.set_dimensions(*({**environment, **dimensions} for dimensions in dimension_sets or ({},)))
    for name, (value, unit) in metrics.items():
        logger.put_metric(name, value, unit)
    await logger.flush()
