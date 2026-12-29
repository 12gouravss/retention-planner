-- Which payment method has the highest churn rate within each contract type?
WITH groups AS (
    SELECT Contract, PaymentMethod,
           COUNT(*)               AS customers,
           ROUND(AVG(churned), 3) AS churn_rate
    FROM customers
    GROUP BY Contract, PaymentMethod
)
SELECT *,
       RANK() OVER (PARTITION BY Contract ORDER BY churn_rate DESC) AS risk_rank
FROM groups
ORDER BY Contract, risk_rank
