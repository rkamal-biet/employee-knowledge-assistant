---
title: Project Beta - Churn Model Summary
doc_type: project
related_entity: Project Beta
---

Project Beta delivers a customer churn prediction service. Vikram Singh built the gradient boosting model achieving an AUC of 0.89 on the holdout set. Arjun Das prepared the feature pipelines using Pandas and SQL over the analytics warehouse. Priya Nair oversees the project as Data Science Manager.

The model is served via a FastAPI endpoint and retrained weekly. Known risk: feature drift in the payments data source; a monitoring dashboard is planned for Q4 2026.
