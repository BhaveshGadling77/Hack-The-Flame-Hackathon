"""Whose own word settles a question: who keeps a standard or a law, who brings out a report or a prize, whose manual or office sets a limit. Their sites are searched as well, whatever others write."""
import re

from .editions import looks_back, newest_year

# Who publishes a standard or a law, whatever others write about it. Their own words settle a question about it.
KEEPERS = [(re.compile(rf"\b(?:{names})\b"), site) for names, site in (
    ("W3C|WCAG|ARIA|SVG|XPath|XSLT|XQuery|RDF|SPARQL|SHACL|WebAuthn|WebRTC|CSS", "w3.org"),
    ("ECMAScript|JavaScript|HTML5?|DOM|WebAssembly", "developer.mozilla.org"),
    ("NIST|FIPS", "nist.gov"), ("Unicode|UTF-(?:8|16|32)", "unicode.org"), ("GDPR|(?:Digital (?:Services|Markets)|EU AI) Act", "europa.eu"),
    (r"U\.?S\.? Constitution|(?:First|Second|Third|(?:[A-Z]\w+-)?(?:first|second|third|fifth|ninth)|[A-Z]\w+(?:-\w+)?th) Amendment|\d+(?:st|nd|rd|th) Amendment", "constitution.congress.gov archives.gov"),  # the first of them often refuses to answer
    (r"(?:Linux|POSIX)\b.*\b(?:system calls?|syscalls?|man(?:ual)? pages?)|O_[A-Z]{4,}|(?:open|fork|clone|mmap|epoll_\w+|ioctl|socket)\([23]\)", "man7.org"),
    (r"Universal Declaration of Human Rights|(?:UN|United Nations) Charter|Charter of the United Nations", "un.org"), ("Paris Agreement|Kyoto Protocol|UNFCCC", "unfccc.int"),
    (r"\d+ (?:CFR|C\.F\.R)|Code of Federal Regulations", "ecfr.gov law.cornell.edu"), (r"\d+ (?:USC|U\.S\.C)|United States Code", "law.cornell.edu uscode.house.gov"),
    (r"(?:UK|United Kingdom|British)\b.*\bAct (?:1[89]|20)\d\d|Act (?:1[89]|20)\d\d\b.*\b(?:UK|United Kingdom)", "legislation.gov.uk"))]


# Who brings out the figures, reports and prizes that people ask the newest of. What others wrote about them is soon out of date.
PUBLISHERS = [(re.compile(rf"\b(?:{names})\b"), site) for names, site in (
    (r"FOMC|Federal Reserve|[Ff]ederal funds", "federalreserve.gov"), ("ECB|European Central Bank", "ecb.europa.eu"), ("Bank of England|Bank Rate", "bankofengland.co.uk"),
    ("RBI|Reserve Bank of India", "rbi.org.in"), ("BLS|Employment Situation|Consumer Price Index Summary", "bls.gov"), (r"IRS|401\(k\)", "irs.gov"), ("SSA|Social Security", "ssa.gov"),
    ("FBI|IC3|Internet Crime Report", "ic3.gov fbi.gov"), ("World Happiness Report", "worldhappiness.report"), ("IPCC", "ipcc.ch"), ("WHO|World Health Organization", "who.int"),
    ("UNHCR", "unhcr.org"), ("UNESCO", "unesco.org"), ("UNICEF", "unicef.org"), ("IMF|World Economic Outlook", "imf.org"), ("World Bank", "worldbank.org"), ("WTO", "wto.org"), ("OECD", "oecd.org"),
    ("FAO|State of Food Security", "fao.org"), ("IEA|World Energy Outlook", "iea.org"), ("SIPRI", "sipri.org"), ("Freedom House|Freedom in the World", "freedomhouse.org"),
    ("Transparency International|Corruption Perceptions Index", "transparency.org"), ("UNDP|Human Development (?:Report|Index)", "undp.org"), ("WMO|State of the Global Climate", "wmo.int"),
    ("Global Carbon (?:Budget|Project)", "globalcarbonbudget.org"), ("CDC", "cdc.gov"), ("FDA", "fda.gov"), ("CBO", "cbo.gov"), ("EIA", "eia.gov"), ("ONS|Office for National Statistics", "ons.gov.uk"),
    ("Eurostat", "ec.europa.eu"), ("ACM|Turing Award", "acm.org"), ("Abel Prize", "abelprize.no"), ("Pulitzer", "pulitzer.org"), ("Booker Prize", "thebookerprizes.com"), ("Fields Medal", "mathunion.org"),
    ("Nobel", "nobelprize.org"), ("NeurIPS|NIPS", "neurips.cc"), ("ICML", "icml.cc"), ("ICLR", "iclr.cc"), ("CVPR|ICCV", "thecvf.com"), ("AAAI", "aaai.org"), ("KDD", "kdd.org"),
    ("Stack Overflow Developer Survey", "survey.stackoverflow.co"), ("OWASP", "owasp.org"), ("CWE", "cwe.mitre.org"), ("CISA", "cisa.gov"), ("TOP500", "top500.org"), ("TIOBE", "tiobe.com"),
    ("DORA|State of DevOps", "dora.dev"), ("Octoverse", "github.blog"), ("IUCN|Red List", "iucnredlist.org"),
    # standards
    ("CVSS|EPSS|Common Vulnerability Scoring System", "first.org"), ("PCI DSS|PCI Data Security Standard", "pcisecuritystandards.org"), ("ECMAScript|ECMA-262", "ecma-international.org tc39.es"),
    (r"C\+\+ [Ss]tandard|ISO/IEC 14882", "isocpp.org iso.org"), (r"ISO(?:/IEC|/IEEE)*(?:/IEEE)? ?\d+", "iso.org"), ("OpenAPI", "openapis.org"), ("GraphQL", "graphql.org"), ("JSON Schema", "json-schema.org"),
    ("Bluetooth", "bluetooth.com"), (r"USB(?:4| ?\d\.\d| Type-C)?(?= .*(?:[Ss]pec|[Vv]ersion|[Ss]tandard))", "usb.org"), (r"Wi-Fi \d|WPA\d", "wi-fi.org"), ("PCI Express|PCIe", "pcisig.com"), ("HDMI", "hdmi.org"), ("DisplayPort", "vesa.org"),
    ("OpenGL|Vulkan|OpenCL|glTF|OpenXR|SYCL", "khronos.org"), ("OpenMP", "openmp.org"), ("MPI(?= .*[Ss]tandard)|Message Passing Interface", "mpi-forum.org"), ("UEFI|ACPI", "uefi.org"), ("RISC-V", "riscv.org"), ("MQTT|SAML|STIX|OpenDocument", "oasis-open.org"),
    ("OpenTelemetry", "opentelemetry.io"), ("SOC 2|AICPA", "aicpa-cima.com"), ("CIS Controls|CIS Benchmarks?", "cisecurity.org"), ("COBIT", "isaca.org"), ("MITRE ATT&CK", "attack.mitre.org"), ("Basel (?:III|IV)|BIS", "bis.org"),
    # manuals and guidelines
    (r"DSM(?:-\S+)?|Diagnostic and Statistical Manual", "psychiatry.org"), (r"ICD-1\d|International Classification of Diseases", "who.int"), ("APA [Ss]tyle|Publication Manual of the American Psychological Association", "apa.org"),
    ("MLA", "mla.org"), ("Chicago Manual of Style", "chicagomanualofstyle.org uchicago.edu"), ("Dietary Guidelines for Americans", "dietaryguidelines.gov"), ("Incoterms", "iccwbo.org"), ("PMBOK", "pmi.org"), ("Scrum Guide", "scrumguides.org"),
    ("GOLD [Rr]eport", "goldcopd.org"), ("GINA", "ginasthma.org"), ("KDIGO", "kdigo.org"), ("NCCN", "nccn.org"), ("Declaration of Helsinki|World Medical Association", "wma.net"), ("Beers Criteria", "americangeriatrics.org"),
    ("FIFA", "fifa.com"), ("Laws of the Game", "theifab.com"), ("FIDE", "fide.com"), ("NFPA|National Electrical Code|NEC", "nfpa.org"), ("International Building Code|IBC", "iccsafe.org"), ("ASHRAE", "ashrae.org"),
    # reports and statistics
    (r"BEA|Bureau of Economic Analysis|(?:GDP|gross domestic product)\b.*\b(?:estimate|quarter)", "bea.gov"), ("Consumer Price Index|Producer Price Index|Bureau of Labor Statistics|unemployment rate", "bls.gov"), ("Census Bureau|American Community Survey", "census.gov"),
    ("World Population Prospects|World Urbanization Prospects", "population.un.org un.org"), ("Sustainable Development Goals Report|SDG Report", "un.org"), ("World Drug Report|UNODC", "unodc.org"), ("UNEP|Emissions Gap Report", "unep.org"),
    ("World Economic Forum|Global Risks Report|Global Gender Gap|Future of Jobs", "weforum.org"), ("Press Freedom Index|Reporters Without Borders", "rsf.org"), ("Global Innovation Index|WIPO", "wipo.int"), ("Global Peace Index", "visionofhumanity.org"),
    ("Global Hunger Index", "globalhungerindex.org"), ("Living Planet", "worldwildlife.org panda.org"), ("PISA", "oecd.org"), ("TIMSS|PIRLS", "iea.nl"), ("NOAA|State of the Climate", "noaa.gov"), ("NAEP|NCES", "ed.gov"),
    ("Academic Ranking of World Universities|Shanghai Ranking", "shanghairanking.com"), ("QS World University Rankings?", "topuniversities.com"), ("Verizon|DBIR|Data Breach Investigations Report", "verizon.com"), ("AI Index", "hai.stanford.edu"),
    ("State of JS|State of JavaScript", "stateofjs.com"), ("Academy Awards?|Oscars?", "oscars.org"), ("Grammys?", "grammy.com"), ("MLPerf|MLCommons", "mlcommons.org"), ("Berkshire Hathaway", "berkshirehathaway.com"))]
# Whose word counts on a limit, a fee, a default or a deadline: the maker's manual, or the office that sets it.
HANDBOOKS = [(re.compile(rf"(?<![\w.-])(?:{names})(?![\w-])"), site) for names, site in (
    (r"AWS|Amazon (?!\.)[A-Z]\w+|DynamoDB|SQS|SNS|S3|EC2|Lambda|Aurora|CloudFront|Route 53", "docs.aws.amazon.com"), (r"Azure(?: \w+)?|SQL Server|\.NET|Power BI|Microsoft (?:365|Teams)|SharePoint", "learn.microsoft.com"),
    ("Google Cloud|Cloud Run|BigQuery|Firestore|Pub/Sub|GKE|Cloud Functions", "cloud.google.com docs.cloud.google.com"), ("Gmail|Google (?:Drive|Workspace|Docs|Sheets|Meet)", "support.google.com"), ("Firebase", "firebase.google.com"),
    ("Kubernetes|kubelet|etcd", "kubernetes.io"), ("Docker(?: Hub| Compose)?|Dockerfile", "docs.docker.com"), ("GitHub(?: Actions)?", "docs.github.com"), ("GitLab", "docs.gitlab.com"), ("Bitbucket|Jira|Confluence", "support.atlassian.com"),
    ("PostgreSQL|Postgres", "postgresql.org"), ("MySQL|InnoDB", "dev.mysql.com"), ("MariaDB", "mariadb.com"), ("SQLite", "sqlite.org"), ("MongoDB|BSON", "mongodb.com"), ("Redis", "redis.io"), ("Cassandra", "cassandra.apache.org"), ("Kafka", "kafka.apache.org"),
    ("Elasticsearch|Kibana", "elastic.co"), ("RabbitMQ", "rabbitmq.com"), ("NGINX|nginx|Nginx", "nginx.org"), ("Apache HTTP(?:D| Server)?|httpd", "httpd.apache.org"), ("HAProxy", "haproxy.com"), ("Terraform|Vault|Consul", "developer.hashicorp.com"),
    ("Cloudflare(?: \\w+)?", "developers.cloudflare.com"), ("Vercel", "vercel.com"), ("Netlify", "docs.netlify.com"), ("Heroku", "devcenter.heroku.com"), ("Supabase", "supabase.com"), ("Fly\\.io", "fly.io"), ("DigitalOcean", "docs.digitalocean.com"),
    ("Stripe", "docs.stripe.com"), ("Twilio|SendGrid", "twilio.com"), ("Slack", "docs.slack.dev slack.com"), ("Discord", "docs.discord.com discord.com"), ("Shopify", "shopify.dev"), ("Notion", "developers.notion.com"), ("Salesforce", "developer.salesforce.com"),
    ("OpenAI|ChatGPT", "platform.openai.com openai.com"), ("Anthropic|Claude", "platform.claude.com anthropic.com"), ("npm", "docs.npmjs.com"), ("PyPI", "pypi.org"), ("Node\\.js", "nodejs.org"), ("Python", "docs.python.org"), (r"Git|git(?= (?:add|bisect|branch|checkout|cherry-pick|clone|commit|config|diff|fetch|log|merge|pull|push|rebase|reflog|reset|restore|revert|stash|submodule|switch|tag|worktree|hooks?|attributes)s?\b)", "git-scm.com"),
    ("Kotlin", "kotlinlang.org"), (r"Java (?=.*(?:[Ll]anguage|JLS|SE))", "docs.oracle.com"), ("Swift(?!UI)", "docs.swift.org"), ("Ruby", "docs.ruby-lang.org"), ("PHP", "php.net"), ("Scala", "docs.scala-lang.org"), ("Elixir", "hexdocs.pm"), ("C#", "learn.microsoft.com"),
    (r"[Bb]ash|GNU \w+|[Mm]akefile|GCC|gcc", "gnu.org"), ("systemd|journald", "freedesktop.org man7.org"), ("[Cc]url|libcurl", "curl.se"), ("CMake", "cmake.org"), ("OpenSSH|ssh_config|sshd_config", "man.openbsd.org"), ("Linux kernel|cgroups?", "docs.kernel.org"),
    ("Oracle Database", "docs.oracle.com"), ("Snowflake", "docs.snowflake.com"), ("Databricks", "docs.databricks.com"), ("Grafana|Loki", "grafana.com"), ("Prometheus", "prometheus.io"), ("Datadog", "docs.datadoghq.com"),
    ("Android|Google Play", "developer.android.com"), ("iOS|App Store|SwiftUI|Xcode", "developer.apple.com"), ("Chrome", "developer.chrome.com"), ("YouTube", "support.google.com"), ("WhatsApp", "whatsapp.com"),
    # more of the software that people set up themselves
    ("Django", "docs.djangoproject.com"), ("Flask|Jinja|Werkzeug", "palletsprojects.com"), ("Rails|ActiveRecord", "guides.rubyonrails.org"), ("Laravel", "laravel.com"), ("Spring(?: Boot| Framework)?", "docs.spring.io"), ("Celery", "docs.celeryq.dev"),
    ("Next\\.js", "nextjs.org"), ("React", "react.dev"), ("TypeScript", "typescriptlang.org"), ("Playwright", "playwright.dev"), ("Rust|Cargo", "doc.rust-lang.org"), ("Go(?:lang)?(?= .*(?:[Ll]anguage|[Ss]pec|memory model|module|generics|goroutine|garbage|GC|GOMAXPROCS|http|map|slice|channel|default))", "go.dev pkg.go.dev"),
    ("Helm", "helm.sh"), ("Istio", "istio.io"), ("Envoy", "envoyproxy.io"), ("gRPC", "grpc.io"), ("Protocol Buffers|[Pp]rotobuf", "protobuf.dev"), ("Ansible", "docs.ansible.com"), ("Jenkins", "jenkins.io"), ("CircleCI", "circleci.com"),
    ("Spark", "spark.apache.org"), ("Airflow", "airflow.apache.org"), ("Flink", "flink.apache.org"), ("Hadoop|HDFS|YARN", "hadoop.apache.org"), ("ZooKeeper", "zookeeper.apache.org"), ("Tomcat", "tomcat.apache.org"), ("ClickHouse", "clickhouse.com"),
    ("CockroachDB", "cockroachlabs.com"), ("Neo4j", "neo4j.com"), ("InfluxDB", "docs.influxdata.com"), ("DuckDB", "duckdb.org"), ("[Mm]emcached", "memcached.org docs.memcached.org"), ("systemd|journald", "freedesktop.org"), ("Linux kernel", "docs.kernel.org"),
    ("OpenSSH|sshd?|sshd_config", "man.openbsd.org"), ("OpenSSL", "docs.openssl.org"), ("[Cc]url|libcurl", "curl.se"), ("Hugging Face", "huggingface.co"), ("Zoom", "support.zoom.com"), ("Dropbox", "help.dropbox.com"), ("Figma", "help.figma.com"),
    ("Okta", "help.okta.com developer.okta.com"), ("Auth0", "auth0.com"), ("PayPal", "developer.paypal.com"), ("Instagram|Facebook|Meta (?:Graph|Marketing) API", "developers.facebook.com"), ("LinkedIn", "linkedin.com learn.microsoft.com"), ("Reddit", "reddit.com"),
    # offices
    (r"HSA|401\(k\)|IRA|IRS|standard deduction|estate tax|gift tax|mileage rate|Earned Income Tax Credit", "irs.gov"), ("[Pp]overty (?:[Gg]uidelines?|[Ll]evel)", "aspe.hhs.gov"), ("Medicare|Medicaid|CMS", "cms.gov medicare.gov"), ("HIPAA|HHS", "hhs.gov"),
    ("FLSA|FMLA|[Ff]ederal minimum wage|Department of Labor", "dol.gov"), ("OSHA", "osha.gov"), ("EPA|Clean Air Act|Safe Drinking Water Act", "epa.gov"), ("FAA", "faa.gov ecfr.gov"), ("FCC", "fcc.gov"), ("FTC|COPPA", "ftc.gov"), ("FDIC", "fdic.gov"),
    (r"Form (?:8-K|10-K|10-Q|S-1|13F|D)|SEC", "sec.gov"), ("USCIS|H-1B|I-\\d{3}|green card", "uscis.gov"), ("TSA", "tsa.gov"), ("USPS", "usps.com"), ("FEC", "fec.gov"), ("CBP", "cbp.gov"), ("State Department|US passport", "travel.state.gov"),
    ("NIH|[Tt]olerable upper intake|[Rr]ecommended [Dd]ietary [Aa]llowance|RDA", "ods.od.nih.gov nih.gov"), ("Truth in Lending|TILA|RESPA|Regulation [BEZ]|CFPB|Fair Credit Reporting Act", "consumerfinance.gov"), ("USDA", "usda.gov"), ("SBA", "sba.gov"),
    ("FHFA|[Cc]onforming loan", "fhfa.gov"), ("HUD|FHA", "hud.gov"), ("Pell Grant|FAFSA|[Ff]ederal student (?:loan|aid)|(?:Direct|PLUS) [Ll]oans?", "studentaid.gov"), ("NHTSA", "nhtsa.gov"), ("FINRA|pattern day trader", "finra.org"), ("CFTC", "cftc.gov"),
    ("USPTO|(?:US|U\\.S\\.) (?:patent|trademark)", "uspto.gov"), ("Copyright Office", "copyright.gov"), ("EEOC", "eeoc.gov"), ("NLRB", "nlrb.gov"), ("DHS|REAL ID", "dhs.gov"), ("DEA", "dea.gov"), ("VA (?:loan|disability|funding)", "va.gov"), ("NPS|National Park Service", "nps.gov"),
    ("TFSA|RRSP|Canad(?:a|ian)", "canada.ca"), ("ATO|[Ss]uperannuation|Australian? (?:tax|visa|minimum)", "ato.gov.au"), ("Irish|Ireland|Revenue Commissioners", "revenue.ie citizensinformation.ie"), ("Mindestlohn|German (?:statutory )?minimum wage", "bmas.de destatis.de"),
    (r"(?:UK|British)\b.*\b(?:tax|allowance|wage|VAT|pension|visa|passport)|HMRC|National Insurance|National (?:Living|Minimum) Wage|Universal Credit", "gov.uk"), ("Schengen|EU (?:regulation|directive)", "europa.eu"))]
SETS_A_LIMIT = re.compile(r"\b(?:limits?|maximum|minimum|max|min|thresholds?|fees?|amounts?|allowance|deadline|premium|deduction|exemption|penalt(?:y|ies)|fines?|quotas?|rates?|size|default|timeout|retention|how (?:much|long|large|many)|age|eligib\w+|guidelines?|spec(?:ification)?s?|semantics|syntax|exposure|"
                          r"standards?|value|requirements?|levels?|(?:business )?days|weeks|months|hours|term|duration|weight|height|required|allowed|permitted|documentation|docs|manual|reference|official|config\w*|settings?|directive|parameters?|options?)\b", re.I)
IN_A_SERIES = re.compile(r"\b(?:editions?|versions?|revisions?|reports?|releases?|estimates?|statements?|index|survey|outlook|prospects|guidelines?|handbook|manual|specifications?|20\d\d)\b", re.I)


def kept_by(query: str) -> list[str]:
    """The sites of whoever has the last word on what is asked."""
    tables = [PUBLISHERS, KEEPERS] if newest_year(query) or looks_back(query) or IN_A_SERIES.search(query) or SETS_A_LIMIT.search(query) else [KEEPERS]
    tables += [HANDBOOKS] if SETS_A_LIMIT.search(query) else []
    return next((sites.split() for table in tables for names, sites in table if names.search(query)), [])
