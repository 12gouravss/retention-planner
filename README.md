# Retention planner

**[Open the live demo](https://gourav-retention-planner.streamlit.app/)**

A churn model tells you who may leave. It does not tell you **who is worth an offer and who would stay because of one**.
That is what I wanted to find out here.

During my internship at Anurva I predicted customer churn on confidential company data. Here I went further with the same problem on
public data. No company data, code or results are in it.

What I found:

1. **Uplift works better than risk.** I got 7.3 extra visits per 100 emails when I chose customers by uplift, and 4.5 when I chose by risk.
2. **A personal message was not worth it.** One good email for everybody did as well as a model that picks the email for each person.
3. **Looking at a test too often misleads you.** With 42 looks, 32% of the tests without any effect looked like a success or a harm. With a safe interval it is 2%.

![Offer list](media/offer-list.png)

## Results

**1. Who may leave?** Tested once on 1,409 customers the model had never seen.

| | |
|---|---|
| ROC-AUC | 0.84 (95% interval 0.82 to 0.86) |
| Leaving customers among the riskiest 20% | 50% |
| LightGBM compared with logistic regression | +0.002 AUC (interval -0.005 to +0.008), so the simple model stays |

**2. Whose decision can an email change?** A real campaign with 42,693 customers. Chance decided who got the email.

| If 30% of customers get the email | Extra visits per 100 emails | 95% interval |
|---|---|---|
| Customers least likely to come back | 4.5 | 3.6 to 5.4 |
| Customers most likely to visit | 3.9 | 2.6 to 5.1 |
| **Customers chosen by the uplift model** | **7.3** | 6.2 to 8.5 |

The uplift model brings 2.8 more visits per 100 emails than choosing by risk (interval 1.5 to 4.1).
In a second campaign (42,613 customers) it also beat choosing by risk, by 2.8 (1.0 to 4.3), but simply writing to the
most likely visitors worked just as well (+0.3, interval -1.4 to +1.5). So the extra model is not always worth it.

**3. Which message for whom?** All three groups of the campaign, 64,000 customers, six strategies.

| Strategy | Visits per 100 customers | Compared with the men's email for everybody (95% interval) |
|---|---|---|
| Nobody gets an email | 10.6 | -7.6 (-8.3 to -7.0) |
| Women's email to everybody | 15.2 | -3.1 (-3.8 to -2.4) |
| Men's email to everybody | 18.2 | |
| Women's email only to buyers of women's products | 18.4 | +0.2 (-0.3 to +0.6) |
| Model picks the email | 18.1 | -0.15 (-0.49 to +0.20) |
| Model picks the email or none | 17.9 | -0.39 (-0.75 to -0.03) |

So: test which email is best, and don't build a model to personalise it. If there is only budget for some customers, the uplift
model from step 2 decides who gets it.

**4. When is a test done?** 2,000 tests without any effect, each checked 42 times:

| | False alarms |
|---|---|
| Normal 95% interval, stop at the first good-looking result | 32% |
| Normal 95% interval, check once at the end | 6% |
| Safe interval, check as often as you like | 2% |

On the real women's campaign, the safe method stopped after 2,500 customers in the middle case. The campaign used 42,693.

**5. Can a language model write the offers?** Two open models, 30 drafts each, read after the rules had checked them. At first, all 60 final texts
passed my rules, and reading them showed why that means little: some spoke as if they were the customer, and none said how to get
the credit. After two rounds of better rules and a clearer prompt, on other customers:

| Model, on a normal processor | Passed all rules at the first try | Still wrong when read |
|---|---|---|
| Qwen2.5 1.5B | 29 of 30 | 6 (for example "use the credit for any other product") |
| Qwen2.5 7B | 30 of 30 | 1 (thanked for a phone call that is not in the facts) |

So rules alone are not enough. That is why a person approves every offer.

**6. Which kinds of customers are there?** K-means on what customers buy and for how long. The method never sees who left.

| Group | Share | Left, training customers | Left, unseen customers (95% interval) |
|---|---|---|---|
| New and not bound: about 13 months here, almost all on monthly contracts | 47% | 46% | 44% (41 to 48) |
| Loyal with many extras: about 5 years here | 28% | 11% | 12% (9 to 16) |
| Mostly phone only: small bills | 25% | 9% | 9% (6 to 12) |

The number of groups was chosen by stability: built from two different halves of the customers, three groups come out almost the same
(0.96 of 1), five groups do not (0.75). The groups help to describe customers, but not to choose who gets an offer: a plain table of
contract type and internet service sorts customers better (ROC-AUC 0.79 against 0.72).

**7. Who approves?** Fixed rules check each draft, and a person decides in [VierAugen](https://github.com/12gouravss/vieraugen).
In a test run, an approved offer went out once, and a rejected one did not.

## How it works

```mermaid
flowchart LR
    A[Customer data] --> B[Churn risk]
    B --> C[Expected profit and budget]
    C --> D[Draft message]
    D --> E{Fixed rules}
    E -- broken --> D
    E -- fine --> F[Person approves in VierAugen]
    F -- yes --> G[Offer is sent]
    H[Randomised campaign] --> I[Uplift model]
    I -. shows that risk is not enough .-> C
```

![Six strategies](media/which-message.png)

| Folder or file | What it does |
|---|---|
| `retention/` | All the logic: data, models, evaluation, decision, uplift, agent, drift |
| `train_churn.py`, `train_uplift.py`, `train_messages.py`, `train_safe_test.py`, `train_segments.py` | Train, test and save the results |
| `check_test.py` | Is my own offer test done, and which success rate follows from it? |
| `eval_drafts.py` | Scores the drafts of a real language model |
| `release.py` | Lists all trained models and goes back to an older one |
| `app.py`, `api.py` | Planner for people, REST API for other software |
| `score_files.py`, `azure/` | The daily job for customer files, and everything that Azure needs |
| `send_offers.py`, `approval/` | Connection to VierAugen |
| `check_drift.py` | Warns when new customers differ from the training data |
| `sql/` | Churn rate per group, ranked with a window function |

## Run it

```bash
pip install -r requirements-dev.txt
streamlit run app.py                   # the planner
uvicorn api:app --port 8001            # the API, documentation at /docs, monitoring at /metrics
docker compose up --build              # both in Docker
python -m pytest -q                    # the tests
python train_churn.py                  # train again, runs are saved in MLflow
python train_uplift.py && python train_messages.py && python train_safe_test.py && python train_segments.py
python check_test.py --example         # reads a running test and gives a clear answer
python release.py                      # all models, go back with: python release.py use 1
python check_drift.py --example        # what happens if prices rise by 25%
```

On a Mac, LightGBM also needs `brew install libomp`.

**With a language model on your own computer** ([Ollama](https://ollama.com)):
`export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:7b`, then
`python eval_drafts.py 30` to score it

**With approval:** start VierAugen with `VIERAUGEN_HOME` set to the `approval` folder of this project, then use `send_offers.py`.

### On Azure

In a company nobody copies customers into a web page by hand. Another system puts a file into the cloud storage every night, and
the offers should be ready in the morning. So next to the REST API there is a daily job:

```mermaid
flowchart LR
    F[New customer file] --> I[(Blob Storage<br/>incoming)]
    I --> J[Daily job<br/>Container Apps]
    J -- fine --> R[(results<br/>offers.csv, summary.json)]
    J -- mistake in the file --> X[rejected, with row and column]
    J --> L[Logs<br/>no customer numbers]
    G[GitHub: tests pass] -- new image --> J
    G -- new image --> A[REST API with a key]
```

```bash
az login
bash azure/deploy.sh          # everything in azure/main.bicep, prints the address
bash azure/try_job.sh         # uploads a good and a broken example file, starts the job, shows the results
bash azure/deploy.sh remove   # takes everything down
```

- **No stored passwords:** the job signs in with its own identity. It can read new files and write results, nothing else. The
  storage has no account key, and GitHub deploys with a token that is only valid for a short time.
- **Nobody gets two offers:** the job remembers which version of a file it has scored and skips it the next day.
- **A file with a mistake is rejected as a whole.** The summary names the row and the column, never the value, and Azure shows the run
  as failed. Other files are still scored.
- **The data does not stay:** files and results are deleted after 30 days, logs as well.
- **Small costs:** the API sleeps when nobody uses it, the job runs for less than a minute, and the logs have a daily limit.
- **New versions:** after every push GitHub runs the tests, builds the image and updates the API and the job. The old API keeps running
  until the new one answers.

What the last runs did, in the Azure portal under `retention-logs`:

```kusto
ContainerAppConsoleLogs_CL
| extend run = parse_json(Log_s)
| where isnotempty(run.status)
| project TimeGenerated, run.status, run.file, run.customers, run.offers, run.drift_alarm, run.seconds
| order by TimeGenerated desc
```

Both have run on Azure since 2 January 2027, with a student account in the region Spain Central. In the first run the job scored 1,000
customers in 0.4 seconds and rejected the broken file because of a missing column. The customers are the public sample from above.

## Decisions

- **No personal traits:** gender, age group, partner and children are left out. They should not decide who gets an offer.
- **The simple model stays** unless a stronger one is clearly better on the same customers.
- **The language model decides nothing.** It gets the credit and approved topics, never the customer number or the risk.
- **If the language model fails** or breaks a rule twice, a template is used.
- **A worse model never goes live.** It is saved, but the current one stays. Model, numbers and offer list always change together.
- **Monitoring sees no customers.** `/metrics` counts requests, times, offers and drift, without customer numbers.
- **Anything but a clear yes counts as no.** Without approval, nothing is sent.

## Limits

- The churn data and the campaign data come from different companies. The project shows both steps, not one tested system.
- The churn data is an IBM sample about a **fictional** telecom company, one snapshot in time. It shows the method, not facts about
  real customers. The campaign is old and measures website visits, not cancelled contracts.
- The share of customers an offer keeps (30%) is an assumption. A company should run its own randomised test first.
- For the uplift result, each customer was scored by a model that never saw them. In an earlier, smaller test with one 60/40
  split, the lead over choosing by risk was 1.7 and 2.0 in the two campaigns, and both intervals still included zero
  (-0.3 to 3.7 and -0.5 to 4.3). Scoring all customers was added after that.
- Reasons show what the model uses, not what causes a customer to leave.
- The fixed rules catch known mistakes. A person still has to read the message.
- The strategies in step 3 are estimates from an old campaign. A new campaign should confirm them.
- The safe interval holds for large tests, not exactly for very small ones. So `check_test.py` never stops before 500 customers.
  It also needs more customers than a test whose size was planned perfectly.
- The drafts were tested with few kinds of facts, in English only. The rules were improved with the same two models that they are scored on.
- The API has one shared key (`API_KEY`) and no logins for single people. Without the key it belongs inside a company network.

## Data

[IBM Telco Customer Churn](https://github.com/IBM/telco-customer-churn-on-icp4d) and the email test by Kevin Hillstrom
([MineThatData, 2008](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)), copy from
[scikit-uplift](https://github.com/maks-sh/scikit-uplift). Neither file contains names or contact details.

The email test has no clear licence, so it isn't in this repository. The code downloads it when it is first needed and checks that
it is the right file. The churn data is under the Apache 2.0 licence (`data/LICENSE`).

Checked: both files are identical to their source. The churn data has 7,043 unique customers and 11 blank totals, all from customers
who had just joined. 27 of the 1,409 test customers have exactly the same details as a training or validation customer. Without them, the
ROC-AUC stays at 0.84. In the campaign data, the three groups were alike before the emails. `tests/test_data.py` repeats these checks.

## Methods

- Safe interval: [Waudby-Smith et al., asymptotic confidence sequences](https://arxiv.org/abs/2103.06476)
- Value of strategies nobody tried: [Dudik et al., doubly robust policy evaluation](https://arxiv.org/abs/1103.4601)
