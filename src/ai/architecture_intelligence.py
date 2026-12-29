"""Multi-language architecture intelligence from CodeMap's source facts.

Deterministic, offline and evidence-linked. The output describes logical source
groups, not deployed services. It consumes the language-neutral code model and
(optionally) the Step 22 unified graph, which is verified against that model
before use. Neither repository execution nor LLM access is required.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys

from ..analyzers.language_models import ProjectCodeModel
from ..diagram_generators.unified_graph import (
    build_unified_graphs, validate_bundle, read_model,
    paginate_graph, validate_pages, LANGUAGE_NAMES,
)
from ..analyzers.language_scan import is_test_file

SCHEMA_VERSION = "1.0"
RULE_VERSION = "1.0"
VIEW_IDS = ("components", "technologies", "integrations", "entry_points")
ROLE_NAMES = {
    "interface": "Interface / presentation",
    "application": "Application / domain logic",
    "persistence": "Data / persistence",
    "integration": "Integration / infrastructure",
    "support": "Supporting code",
    "packaging": "Packaging / tooling",
    "test": "Test code",
    "unknown": "Unclassified source",
}
ROLE_TOKENS = {
    "interface": {"api", "apis", "route", "routes", "router", "routers", "controller",
                  "controllers", "cli", "cmd", "frontend", "ui", "views", "pages", "presentation"},
    "application": {"service", "services", "domain", "usecase", "usecases", "business",
                    "logic", "processing", "processor", "processors", "pipeline", "pipelines",
                    "workflow", "workflows", "engine", "core", "jobs", "tasks"},
    "persistence": {"db", "database", "databases", "repository", "repositories",
                    "persistence", "storage", "dao", "migrations"},
    "integration": {"adapter", "adapters", "integration", "integrations", "client", "clients",
                    "gateway", "gateways", "infra", "infrastructure", "connector", "connectors"},
    "support": {"util", "utils", "utilities", "helper", "helpers", "common", "shared", "support"},
    "packaging": {"setup", "build", "scripts", "tooling"},
}
ROLE_ICON = {"interface": "application", "application": "component",
             "persistence": "database_access", "integration": "connector",
             "support": "tools", "packaging": "package", "test": "code", "unknown": "file"}
CATEGORY_NAMES = {
    "web_framework": "Web framework", "ui_framework": "UI framework",
    "http_client": "HTTP client", "database_access": "Database access",
    "cache": "Cache client", "messaging": "Messaging client",
    "ml": "Machine learning", "llm": "LLM / agent tooling",
    "data_processing": "Data processing", "cli": "Command-line tooling",
    "deployment_client": "Infrastructure client", "logging": "Logging",
    "image_processing": "Image / video processing", "rpc": "RPC library",
    "url_utilities": "URL / HTTP utilities",
}
ENTRY_STEMS = {"main", "__main__", "index", "app", "application", "server", "cli", "bootstrap"}
ENTRY_NAMES = {"main", "bootstrap", "start", "run"}
MONOREPO_ROOTS = {"apps", "packages", "projects", "services", "modules"}
GENERIC_DIRS = {"src", "source", "lib", "internal", "main"}

# The catalog is deliberately finite and editable. A match means that the
# source imports a recognized spelling; it does not prove installation, use,
# implementation of a protocol, or presence of deployed infrastructure.
# (language family, import prefix, technology, category, icon, default Go name)
CATALOG = (
    ("python", "fastapi", "FastAPI", "web_framework", "fastapi", None),
    ("python", "flask", "Flask", "web_framework", "flask", None),
    ("python", "django", "Django", "web_framework", "django", None),
    ("python", "starlette", "Starlette", "web_framework", "application", None),
    ("python", "requests", "Requests", "http_client", "network", None),
    ("python", "httpx", "HTTPX", "http_client", "network", None),
    ("python", "aiohttp", "aiohttp", "http_client", "network", None),
    ("python", "urllib.request", "urllib.request", "http_client", "network", None),
    ("python", "urllib", "urllib", "url_utilities", "network", None),
    ("python", "sqlalchemy", "SQLAlchemy", "database_access", "sqlalchemy", None),
    ("python", "sqlite3", "SQLite", "database_access", "sqlite", None),
    ("python", "psycopg", "Psycopg", "database_access", "postgresql", None),
    ("python", "psycopg2", "Psycopg 2", "database_access", "postgresql", None),
    ("python", "pymongo", "PyMongo", "database_access", "mongodb", None),
    ("python", "redis", "Redis client", "cache", "redis", None),
    ("python", "pika", "Pika", "messaging", "rabbitmq", None),
    ("python", "kafka", "Kafka Python", "messaging", "kafka", None),
    ("python", "confluent_kafka", "Confluent Kafka", "messaging", "kafka", None),
    ("python", "celery", "Celery", "messaging", "celery", None),
    ("python", "numpy", "NumPy", "data_processing", "numpy", None),
    ("python", "pandas", "pandas", "data_processing", "pandas", None),
    ("python", "torch", "PyTorch", "ml", "pytorch", None),
    ("python", "tensorflow", "TensorFlow", "ml", "tensorflow", None),
    ("python", "sklearn", "scikit-learn", "ml", "scikitlearn", None),
    ("python", "cv2", "OpenCV", "image_processing", "opencv", None),
    ("python", "PIL", "Pillow", "image_processing", "pillow", None),
    ("python", "openai", "OpenAI SDK", "llm", "openai", None),
    ("python", "langchain", "LangChain", "llm", "langchain", None),
    ("python", "langchain_openai", "LangChain OpenAI", "llm", "langchain", None),
    ("python", "langgraph", "LangGraph", "llm", "langgraph", None),
    ("python", "argparse", "argparse", "cli", "cli", None),
    ("python", "click", "Click", "cli", "cli", None),
    ("python", "typer", "Typer", "cli", "cli", None),
    ("python", "logging", "Python logging", "logging", "logs", None),
    ("python", "boto3", "Boto3", "deployment_client", "aws", None),
    ("js", "react", "React", "ui_framework", "display", None),
    ("js", "react-dom", "React DOM", "ui_framework", "display", None),
    ("js", "vue", "Vue", "ui_framework", "display", None),
    ("js", "@angular/core", "Angular", "ui_framework", "display", None),
    ("js", "next", "Next.js", "web_framework", "application", None),
    ("js", "express", "Express", "web_framework", "application", None),
    ("js", "fastify", "Fastify", "web_framework", "application", None),
    ("js", "@nestjs/core", "NestJS", "web_framework", "application", None),
    ("js", "axios", "Axios", "http_client", "network", None),
    ("js", "node-fetch", "node-fetch", "http_client", "network", None),
    ("js", "undici", "Undici", "http_client", "network", None),
    ("js", "node:http", "Node HTTP", "http_client", "network", None),
    ("js", "node:https", "Node HTTPS", "http_client", "network", None),
    ("js", "pg", "node-postgres", "database_access", "postgresql", None),
    ("js", "mysql2", "MySQL2", "database_access", "mysql", None),
    ("js", "mongodb", "MongoDB driver", "database_access", "mongodb", None),
    ("js", "mongoose", "Mongoose", "database_access", "mongodb", None),
    ("js", "@prisma/client", "Prisma Client", "database_access", "database_access", None),
    ("js", "redis", "Redis client", "cache", "redis", None),
    ("js", "ioredis", "ioredis", "cache", "redis", None),
    ("js", "amqplib", "amqplib", "messaging", "rabbitmq", None),
    ("js", "kafkajs", "KafkaJS", "messaging", "kafka", None),
    ("js", "@grpc/grpc-js", "gRPC JS", "rpc", "connector", None),
    ("js", "openai", "OpenAI SDK", "llm", "openai", None),
    ("js", "langchain", "LangChain JS", "llm", "langchain", None),
    ("js", "@langchain/langgraph", "LangGraph JS", "llm", "langgraph", None),
    ("java", "org.springframework.web", "Spring Web", "web_framework", "application", None),
    ("java", "org.springframework.boot", "Spring Boot", "web_framework", "application", None),
    ("java", "jakarta.ws.rs", "Jakarta REST", "web_framework", "application", None),
    ("java", "javax.ws.rs", "JAX-RS", "web_framework", "application", None),
    ("java", "java.net.http", "Java HTTP Client", "http_client", "network", None),
    ("java", "okhttp3", "OkHttp", "http_client", "network", None),
    ("java", "java.sql", "JDBC", "database_access", "database_access", None),
    ("java", "javax.sql", "JDBC DataSource", "database_access", "database_access", None),
    ("java", "org.springframework.data.jpa", "Spring Data JPA", "database_access", "database_access", None),
    ("java", "jakarta.persistence", "Jakarta Persistence", "database_access", "database_access", None),
    ("java", "redis.clients.jedis", "Jedis", "cache", "redis", None),
    ("java", "org.apache.kafka", "Apache Kafka client", "messaging", "kafka", None),
    ("java", "com.rabbitmq.client", "RabbitMQ Java client", "messaging", "rabbitmq", None),
    ("java", "io.grpc", "gRPC Java", "rpc", "connector", None),
    ("go", "net/http", "Go HTTP", "http_client", "network", "http"),
    ("go", "github.com/gin-gonic/gin", "Gin", "web_framework", "application", "gin"),
    ("go", "github.com/gorilla/mux", "Gorilla Mux", "web_framework", "application", "mux"),
    ("go", "github.com/labstack/echo/v4", "Echo", "web_framework", "application", "echo"),
    ("go", "github.com/gofiber/fiber/v2", "Fiber", "web_framework", "application", "fiber"),
    ("go", "database/sql", "Go database/sql", "database_access", "database_access", "sql"),
    ("go", "gorm.io/gorm", "GORM", "database_access", "database_access", "gorm"),
    ("go", "github.com/jackc/pgx/v5", "pgx", "database_access", "postgresql", "pgx"),
    ("go", "github.com/redis/go-redis/v9", "go-redis", "cache", "redis", "redis"),
    ("go", "github.com/segmentio/kafka-go", "kafka-go", "messaging", "kafka", "kafka"),
    ("go", "github.com/rabbitmq/amqp091-go", "AMQP Go client", "messaging", "rabbitmq", "amqp091"),
    ("go", "google.golang.org/grpc", "gRPC Go", "rpc", "connector", "grpc"),
    ("go", "github.com/spf13/cobra", "Cobra", "cli", "cli", "cobra"),
    ("go", "log/slog", "Go slog", "logging", "logs", "slog"),
)

# Recognizable API spellings after import binding normalization. The list is
# intentionally narrow. Constructors and server/API registrations are distinct
# from outbound requests and connection candidates.
API_RULES = {}
def _apis(family, kind, *names):
    for name in names:
        API_RULES[(family, name)] = kind
_apis("python", "http_request", *[f"{p}.{m}" for p in ("requests", "httpx") for m in ("get", "post", "put", "patch", "delete", "head", "request")],
      "urllib.request.urlopen")
_apis("python", "http_client_setup", "requests.Session", "httpx.Client", "httpx.AsyncClient", "aiohttp.ClientSession")
_apis("python", "web_application_setup", "fastapi.FastAPI", "flask.Flask", "starlette.applications.Starlette")
_apis("python", "database_connection", "sqlite3.connect", "psycopg.connect", "psycopg2.connect")
_apis("python", "database_client_setup", "sqlalchemy.create_engine", "sqlalchemy.ext.asyncio.create_async_engine", "pymongo.MongoClient")
_apis("python", "cache_client_setup", "redis.Redis", "redis.StrictRedis", "redis.from_url")
_apis("python", "message_client_setup", "pika.BlockingConnection", "kafka.KafkaProducer", "kafka.KafkaConsumer",
      "confluent_kafka.Producer", "confluent_kafka.Consumer", "celery.Celery")
_apis("python", "llm_client_setup", "openai.OpenAI", "openai.AsyncOpenAI", "langchain_openai.ChatOpenAI")
_apis("js", "http_request", "axios", *[f"axios.{m}" for m in ("get", "post", "put", "patch", "delete", "head", "request")],
      "node-fetch", "undici.fetch", "undici.request", "node:http.request", "node:http.get", "node:https.request", "node:https.get")
_apis("js", "http_client_setup", "axios.create")
_apis("js", "web_application_setup", "express", "fastify", "@nestjs/core.NestFactory.create", "node:http.createServer")
_apis("js", "database_connection", "mongoose.connect", "mysql2.createConnection", "mysql2/promise.createConnection")
_apis("js", "database_client_setup", "pg.Client", "pg.Pool", "mongodb.MongoClient", "@prisma/client.PrismaClient", "mysql2.createPool")
_apis("js", "cache_client_setup", "redis.createClient", "ioredis")
_apis("js", "message_client_setup", "amqplib.connect", "kafkajs.Kafka")
_apis("js", "llm_client_setup", "openai", "openai.OpenAI")
_apis("java", "http_client_setup", "java.net.http.HttpClient.newHttpClient", "java.net.http.HttpClient.newBuilder", "okhttp3.OkHttpClient")
_apis("java", "database_connection", "java.sql.DriverManager.getConnection")
_apis("java", "web_application_setup", "org.springframework.boot.SpringApplication.run")
_apis("java", "cache_client_setup", "redis.clients.jedis.Jedis", "redis.clients.jedis.JedisPool")
_apis("java", "message_client_setup", "org.apache.kafka.clients.producer.KafkaProducer",
      "org.apache.kafka.clients.consumer.KafkaConsumer", "com.rabbitmq.client.ConnectionFactory")
_apis("go", "http_request", "net/http.Get", "net/http.Post", "net/http.PostForm", "net/http.Head")
_apis("go", "http_client_setup", "net/http.NewRequest", "net/http.NewRequestWithContext")
_apis("go", "web_application_setup", "net/http.ListenAndServe", "net/http.ListenAndServeTLS",
      "net/http.Handle", "net/http.HandleFunc", "github.com/gin-gonic/gin.Default", "github.com/gin-gonic/gin.New",
      "github.com/gorilla/mux.NewRouter", "github.com/labstack/echo/v4.New", "github.com/gofiber/fiber/v2.New")
_apis("go", "database_client_setup", "database/sql.Open", "database/sql.OpenDB", "gorm.io/gorm.Open")
_apis("go", "database_connection", "github.com/jackc/pgx/v5.Connect")
_apis("go", "cache_client_setup", "github.com/redis/go-redis/v9.NewClient")
_apis("go", "message_client_setup", "github.com/segmentio/kafka-go.NewReader", "github.com/segmentio/kafka-go.NewWriter",
      "github.com/rabbitmq/amqp091-go.Dial")
_apis("go", "rpc_setup", "google.golang.org/grpc.NewServer", "google.golang.org/grpc.NewClient", "google.golang.org/grpc.Dial")

LIMITATIONS = [
    "Components use directory and filename conventions; their responsibilities and boundaries are hypotheses, not verified deployment units.",
    "Entry points are symbol/file naming candidates. Signatures, launch/config declarations and actual execution are not checked.",
    "Technology matches are import spelling observations, not verified installed packages. Catalog coverage is finite.",
    "Integration candidates require recognized lexical calls, usually matched to imports. Aliasing, variable shadowing, indirect calls, receivers and runtime behavior are not proven.",
    "Bare JavaScript/TypeScript fetch is a name-only candidate; a local/shadowed binding may exist.",
    "Go implicit import names are catalog hypotheses for known package names. Go build settings and actual package selection are not checked.",
    "No argument values, URL endpoints, RPC definitions, route decorators, deployment manifests, runtime traffic or cross-language endpoints are inferred from this code model.",
    "The legacy Python adapter may retain only the first segment of unaliased dotted imports; the original complete import statement is not reconstructed.",
    "All resolved import and call observations occur exactly once in inter-component or intra-component relationship records.",
    "Unresolved observations remain in the Step 22 graph evidence; this layer does not invent their targets.",
]


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _id(prefix, *values):
    return prefix + hashlib.sha256(_canonical(values).encode("utf-8")).hexdigest()[:32].upper()


def _family(language):
    return "js" if language in {"javascript", "typescript"} else language


def _display(text, cap=180):
    result = " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())
    return result if len(result) <= cap else result[:cap-1] + "…"


def _refs(values):
    return [v for _, v in sorted({_canonical(v): v for v in values}.items())]


def _scope(path, language):
    """Name a bounded directory scope. Root files stay independent."""
    p = PurePosixPath(path)
    dirs = list(p.parts[:-1])
    if not dirs:
        return p.name
    # For package-oriented languages, retain the full directory scope rather
    # than collapsing all src/main/java packages to a single group.
    if language in {"java", "go"}:
        return "/".join(dirs)
    # Preserve the actual path prefix, but don't treat src/lib as a separate
    # application. Recognize common monorepo layout without assuming services.
    i = 0
    while i < len(dirs) and dirs[i].lower() in GENERIC_DIRS:
        i += 1
    if i == len(dirs):
        return p.as_posix()
    if dirs[i].lower() in MONOREPO_ROOTS and i + 1 < len(dirs):
        end = i + 2
    else:
        end = i + 1
    return "/".join(dirs[:end])


def _role(path):
    if is_test_file(path):
        return "test", "Test filename or directory convention"
    p = PurePosixPath(path)
    # Prefer near-file directory names over broad outer monorepo directories.
    candidates = [p.stem, *reversed(p.parts[:-1])]
    for expression in candidates:
        tokens = set(re.split(r"[^a-z0-9]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", expression).lower()))
        roles = sorted(role for role, words in ROLE_TOKENS.items() if tokens & words)
        if len(roles) == 1:
            return roles[0], f"Path token in {expression!r}"
        if len(roles) > 1:
            return "unknown", f"Ambiguous path tokens in {expression!r}"
    return "unknown", "No recognized role convention"


def _tech_rule(language, specifier):
    family = _family(language)
    spec = specifier.removeprefix("static ") if language == "java" else specifier
    # Relative paths and local aliases are never guessed as a known package.
    delim = "." if family in {"python", "java"} else "/"
    candidates = [row for row in CATALOG if row[0] == family and
                  (spec == row[1] or (family != "go" and spec.startswith(row[1] + delim)))]
    return max(candidates, key=lambda row: len(row[1])) if candidates else None


def _binding(language, fact, rule):
    value = fact["binding"]
    if language == "go" and value == "<default>" and rule:
        return rule[5]
    if not value or value.startswith("<") or value in {"_", ".", "*"}:
        return None
    return value


def _normalize_api(language, fact, binding, expression):
    """Map a lexical call through one explicit (or catalog Go) import binding."""
    spec = fact["specifier"]
    imported = fact["imported_name"]
    # Strip syntactic invocation modifiers, not arbitrary parts of an expression.
    expr = expression
    for marker in ("new ", "go ", "defer "):
        if expr.startswith(marker):
            expr = expr.removeprefix(marker)
            break
    if expr != binding and not expr.startswith(binding + "."):
        return None
    suffix = expr[len(binding):]
    if language == "java":
        if spec.endswith(".*"):
            return None
        return spec.removeprefix("static ") + suffix
    if language == "go":
        return spec + suffix
    if language == "python":
        if imported:
            return spec + "." + imported + suffix
        # Python's unaliased dotted import binds the first segment.
        if "." in spec and binding == spec.split(".")[0]:
            return expr if expr == spec or expr.startswith(spec + ".") else None
        return spec + suffix
    # JS/TS: default/namespace/CJS bindings refer to the package itself.
    base = spec + "." + imported if imported not in {None, "default", "*"} else spec
    return base + suffix


def _entry_candidates(model, module_components):
    records = []
    modules = {m.id: m for m in model.modules}
    for s in model.symbols:
        m = modules[s.module_id]
        if is_test_file(m.path):
            continue
        stem = PurePosixPath(m.path).stem.lower()
        reason = None
        if m.language == "go" and s.kind == "function" and s.qualified_name == "main.main":
            reason = "Function named main in declared main package"
        elif m.language == "java" and s.kind == "method" and s.name == "main":
            reason = "Method named main; static modifier and signature not verified"
        elif m.language == "python" and s.kind == "function" and s.owner_id is None and (
                s.name == "main" or (stem in ENTRY_STEMS and s.name in ENTRY_NAMES)):
            reason = "Top-level entry-style function name"
        elif m.language in {"javascript", "typescript"} and stem in ENTRY_STEMS:
            if s.kind == "module_scope":
                reason = "Entry-style filename with observed module-scope calls"
            elif s.kind == "function" and s.owner_id is None and s.name in ENTRY_NAMES:
                reason = "Entry-style filename and top-level function name"
        if reason:
            records.append({"id": _id("Q", s.id), "component_id": module_components[m.id],
                            "language": m.language, "symbol_id": s.id, "module_id": m.id,
                            "name": s.qualified_name, "source": asdict(s.source),
                            "status": "entry_point_candidate", "reason": reason})
    # __main__.py is a convention even if no modeled function was extracted.
    existing_modules = {r["module_id"] for r in records}
    for m in model.modules:
        if (m.language == "python" and PurePosixPath(m.path).name == "__main__.py"
                and m.id not in existing_modules and not is_test_file(m.path)):
            records.append({"id": _id("Q", m.id, "file"), "component_id": module_components[m.id],
                            "language": m.language, "symbol_id": None, "module_id": m.id,
                            "name": "__main__.py", "source": {"file": m.path},
                            "status": "entry_point_candidate",
                            "reason": "Python __main__.py module naming convention"})
    return sorted(records, key=lambda r: r["id"])


def build_architecture_intelligence(model: ProjectCodeModel, graph_bundle=None):
    """Return an independently verifiable source-grounded architecture model."""
    model.validate()
    if graph_bundle is None:
        graph_bundle = build_unified_graphs(model)
    else:
        validate_bundle(graph_bundle, model)
    modules = {m.id: m for m in model.modules}
    symbols = {s.id: s for s in model.symbols}
    import_facts = graph_bundle["facts"]["imports"]
    call_facts = graph_bundle["facts"]["calls"]
    facts = {**import_facts, **call_facts}

    # Assign every parsed module to one and only one logical group.
    components, module_components = {}, {}
    for m in sorted(model.modules, key=lambda m: m.id):
        role, reason = _role(m.path)
        scope = _scope(m.path, m.language)
        cid = _id("A", m.language, scope, role)
        if cid not in components:
            components[cid] = {"id": cid, "name": scope, "language": m.language,
                               "role": role, "role_label": ROLE_NAMES[role],
                               "status": "logical_component_candidate",
                               "module_ids": [], "source_refs": [], "role_evidence": [],
                               "symbol_ids": [], "entry_point_ids": [], "technology_ids": [],
                               "integration_candidate_ids": [],
                               "unresolved_import_fact_ids": [], "unresolved_call_fact_ids": [],
                               "internal_import_fact_ids": [], "internal_call_fact_ids": []}
        c = components[cid]
        c["module_ids"].append(m.id)
        c["source_refs"].append({"file": m.path})
        c["role_evidence"].append({"file": m.path, "reason": reason})
        module_components[m.id] = cid
    for s in model.symbols:
        components[module_components[s.module_id]]["symbol_ids"].append(s.id)
    entries = _entry_candidates(model, module_components)
    for e in entries:
        components[e["component_id"]]["entry_point_ids"].append(e["id"])

    # Resolve nothing new. Aggregate already-resolved source facts between
    # component pairs; internal edges are conserved in the component metadata.
    relations = defaultdict(lambda: {"import_fact_ids": [], "call_fact_ids": []})
    for fid, imp in import_facts.items():
        cid = module_components[imp["module_id"]]
        if imp["status"] == "resolved_static_candidate":
            target = module_components[imp["target_module_id"]]
            if cid == target:
                components[cid]["internal_import_fact_ids"].append(fid)
            else:
                relations[cid, target]["import_fact_ids"].append(fid)
        elif imp["status"] == "unresolved":
            components[cid]["unresolved_import_fact_ids"].append(fid)
    for fid, call in call_facts.items():
        cid = module_components[symbols[call["caller_id"]].module_id]
        if call["status"] == "resolved_static_candidate":
            target = module_components[symbols[call["target_id"]].module_id]
            if cid == target:
                components[cid]["internal_call_fact_ids"].append(fid)
            else:
                relations[cid, target]["call_fact_ids"].append(fid)
        else:
            components[cid]["unresolved_call_fact_ids"].append(fid)
    relationships = []
    for (src, dst), ref in sorted(relations.items()):
        i, c = sorted(ref["import_fact_ids"]), sorted(ref["call_fact_ids"])
        relationships.append({"id": _id("R", src, dst), "source": src, "target": dst,
                              "status": "resolved_static_candidate", "runtime_observed": False,
                              "import_fact_ids": i, "call_fact_ids": c,
                              "import_count": len(i), "call_count": len(c),
                              "source_refs": _refs(facts[fid]["source"] for fid in i + c)})

    # Catalog observations and binding index: include all import bindings in
    # ambiguity checks, not just catalog matches. Resolved repository imports
    # must never be treated as installed external libraries.
    technologies, uses, binding_index = {}, defaultdict(list), defaultdict(list)
    unmatched_import_ids, catalog_matches = [], {}
    for fid, imp in import_facts.items():
        module = modules[imp["module_id"]]
        cid = module_components[module.id]
        rule = _tech_rule(module.language, imp["specifier"]) if imp["status"] != "resolved_static_candidate" else None
        binding = _binding(module.language, imp, rule)
        if binding:
            binding_index[module.id, binding].append((fid, imp))
        if imp["status"] == "resolved_static_candidate":
            continue
        if rule is None:
            unmatched_import_ids.append(fid)
            continue
        _, imported_prefix, name, category, icon, _ = rule
        tid = _id("T", _family(module.language), name, category)
        t = technologies.setdefault(tid, {"id": tid, "name": name, "category": category,
                                          "icon_key": icon, "languages": set(), "import_fact_ids": [],
                                          "matched_prefixes": set(),
                                          "status": "observed_import_name"})
        t["languages"].add(module.language)
        t["import_fact_ids"].append(fid)
        t["matched_prefixes"].add(imported_prefix)
        uses[cid, tid].append(fid)
        catalog_matches[fid] = (tid, rule)

    tech_usage = []
    for (cid, tid), ids in sorted(uses.items()):
        ids = sorted(ids)
        components[cid]["technology_ids"].append(tid)
        tech_usage.append({"id": _id("L", cid, tid), "component_id": cid, "technology_id": tid,
                           "import_fact_ids": ids, "observation_count": len(ids),
                           "source_refs": _refs(facts[fid]["source"] for fid in ids),
                           "status": "observed_import_name"})
    for t in technologies.values():
        t["languages"] = sorted(t["languages"])
        t["matched_prefixes"] = sorted(t["matched_prefixes"])
        t["import_fact_ids"] = sorted(t["import_fact_ids"])
        t["source_refs"] = _refs(facts[fid]["source"] for fid in t["import_fact_ids"])

    integrations, matched_call_ids = {}, set()
    names_by_module = defaultdict(set)
    for s in model.symbols:
        names_by_module[s.module_id].add(s.name)
    for fid, call in call_facts.items():
        if call["status"] != "unresolved":
            continue
        symbol = symbols[call["caller_id"]]
        m = modules[symbol.module_id]
        cid, expression = module_components[m.id], call["expression"]
        # The adapters record only lexical expressions. Deliberately avoid
        # nested/chained invocations and wildcard imports.
        normalized = expression
        for marker in ("new ", "go ", "defer "):
            if normalized.startswith(marker):
                normalized = normalized.removeprefix(marker)
                break
        binding = normalized.split(".", 1)[0]
        if not binding or not re.fullmatch(r"[\w$]+", binding):
            continue
        imported = binding_index.get((m.id, binding), [])
        identities = {(imp["specifier"], imp["imported_name"], imp["status"]) for _, imp in imported}
        api = kind = tid = None
        ref_ids = []
        evidence = None
        # An imported name that is also a modeled symbol may be shadowed.
        # Suppress rather than attributing it to an external library.
        if len(identities) == 1 and binding not in names_by_module[m.id]:
            for iid, imp in imported:
                match = catalog_matches.get(iid)
                if match is None:
                    continue
                candidate = _normalize_api(m.language, imp, binding, expression)
                candidate_kind = API_RULES.get((_family(m.language), candidate))
                if candidate_kind:
                    tid, _ = match
                    api, kind = candidate, candidate_kind
                    ref_ids.append(iid)
                    evidence = ("catalog_go_default_binding" if m.language == "go" and imp["binding"] == "<default>"
                                else "lexical_call_with_import")
        elif (not imported and m.language in {"javascript", "typescript"}
              and expression == "fetch" and binding not in names_by_module[m.id]):
            api, kind, evidence = "fetch", "http_request", "name_only_candidate"
        if not kind:
            continue
        matched_call_ids.add(fid)
        # Group within a component and API spelling/status, never across
        # different callers solely on a common unresolved symbol.
        iid = _id("X", cid, symbol.id, tid, api, evidence)
        row = integrations.setdefault(iid, {
            "id": iid, "component_id": cid, "caller_id": symbol.id, "module_id": m.id,
            "language": m.language, "technology_id": tid, "api": api, "kind": kind,
            "status": "integration_candidate", "evidence_kind": evidence,
            "import_fact_ids": set(), "call_fact_ids": [], "expressions": set(),
            "destination": None, "runtime_observed": False,
        })
        row["import_fact_ids"].update(ref_ids)
        row["call_fact_ids"].append(fid)
        row["expressions"].add(expression)
    for x in integrations.values():
        x["import_fact_ids"] = sorted(x["import_fact_ids"])
        x["call_fact_ids"] = sorted(x["call_fact_ids"])
        x["expressions"] = sorted(x["expressions"])
        x["source_refs"] = _refs(facts[fid]["source"] for fid in x["import_fact_ids"] + x["call_fact_ids"])
        x["observation_count"] = len(x["call_fact_ids"])
        components[x["component_id"]]["integration_candidate_ids"].append(x["id"])

    for c in components.values():
        for k in ("symbol_ids", "entry_point_ids", "technology_ids", "integration_candidate_ids",
                  "unresolved_import_fact_ids", "unresolved_call_fact_ids", "internal_import_fact_ids", "internal_call_fact_ids"):
            c[k] = sorted(c[k])
        c["counts"] = {"modules": len(c["module_ids"]), "symbols": len(c["symbol_ids"]),
                       "entry_points": len(c["entry_point_ids"]), "technologies": len(c["technology_ids"]),
                       "integration_candidates": len(c["integration_candidate_ids"]),
                       "unresolved_imports": len(c["unresolved_import_fact_ids"]),
                       "unresolved_calls": len(c["unresolved_call_fact_ids"])}
        c["description"] = (f'{LANGUAGE_NAMES[c["language"]]} · {c["role_label"]} candidate · '
                            f'{c["counts"]["modules"]} source file(s) in {c["name"]}. '
                            f'{c["counts"]["entry_points"]} entry-point candidate(s).')

    # Profile is multi-label, never a forced single system category.
    category_groups = {
        "ui_framework": "UI application candidate", "web_framework": "Web application candidate",
        "cli": "CLI application candidate", "ml": "ML-related source candidate",
        "llm": "LLM-related source candidate", "data_processing": "Data-processing source candidate",
        "image_processing": "Image/video-processing source candidate",
    }
    profile = []
    for cat, title in category_groups.items():
        t_ids = sorted(t["id"] for t in technologies.values() if t["category"] == cat)
        if t_ids:
            refs = sorted({fid for tid in t_ids for fid in technologies[tid]["import_fact_ids"]})
            profile.append({"label": title, "status": "import_based_candidate", "technology_ids": t_ids,
                            "import_fact_ids": refs, "source_refs": _refs(facts[fid]["source"] for fid in refs)})

    web_setup = [x for x in integrations.values() if x["kind"] == "web_application_setup"]
    if web_setup:
        profile.append({"label": "Web application setup candidate", "status": "lexical_api_candidate",
                        "integration_candidate_ids": sorted(x["id"] for x in web_setup),
                        "call_fact_ids": sorted(fid for x in web_setup for fid in x["call_fact_ids"]),
                        "source_refs": _refs(r for x in web_setup for r in x["source_refs"])})

    document = {
        "schema_version": SCHEMA_VERSION, "rule_version": RULE_VERSION,
        "code_model_fingerprint": model.fingerprint(),
        "unified_graph_fingerprint": hashlib.sha256(_canonical(graph_bundle).encode("utf-8")).hexdigest(),
        "runtime_verified": False, "coverage": model.coverage,
        "source_model_limitations": list(model.limitations), "limitations": list(LIMITATIONS),
        "profile_candidates": profile, "components": sorted(components.values(), key=lambda c: c["id"]),
        "module_components": dict(sorted(module_components.items())), "relationships": relationships,
        "entry_points": entries, "technologies": sorted(technologies.values(), key=lambda t: t["id"]),
        "technology_usage": tech_usage, "integration_candidates": sorted(integrations.values(), key=lambda r: r["id"]),
        "unclassified_import_fact_ids": sorted(unmatched_import_ids),
        "unmatched_unresolved_call_fact_ids": sorted(fid for fid, c in call_facts.items()
                                                      if c["status"] == "unresolved" and fid not in matched_call_ids),
        "facts": {"imports": import_facts, "calls": call_facts},
        "metrics": {"modules": len(modules), "symbols": len(symbols), "components": len(components),
                    "component_relationships": len(relationships), "entry_point_candidates": len(entries),
                    "technologies": len(technologies), "technology_usage_links": len(tech_usage),
                    "integration_candidates": len(integrations), "matched_integration_call_observations": len(matched_call_ids),
                    "resolved_import_candidates": graph_bundle["metrics"]["resolved_import_candidates"],
                    "resolved_call_candidates": graph_bundle["metrics"]["resolved_call_candidates"],
                    "unresolved_imports": graph_bundle["metrics"]["unresolved_imports"],
                    "unresolved_calls": graph_bundle["metrics"]["unresolved_calls"]},
    }
    _validate_conservation(document, model)
    return document


def _validate_conservation(doc, model):
    comps = doc["components"]
    if Counter(mid for c in comps for mid in c["module_ids"]) != Counter(m.id for m in model.modules):
        raise ValueError("Component assignment lost or duplicated modules")
    if Counter(sid for c in comps for sid in c["symbol_ids"]) != Counter(s.id for s in model.symbols):
        raise ValueError("Component assignment lost or duplicated symbols")
    for kind in ("import", "call"):
        expected = Counter(fid for fid, f in doc["facts"][kind + "s"].items()
                           if f["status"] == "resolved_static_candidate")
        actual = Counter(fid for r in doc["relationships"] for fid in r[kind + "_fact_ids"])
        actual.update(fid for c in comps for fid in c["internal_" + kind + "_fact_ids"])
        if actual != expected:
            raise ValueError("Component relationships lost or duplicated resolved observations")
    expected_nonlocal = Counter(fid for fid, f in doc["facts"]["imports"].items()
                                if f["status"] != "resolved_static_candidate")
    observed = Counter(fid for u in doc["technology_usage"] for fid in u["import_fact_ids"])
    observed.update(doc["unclassified_import_fact_ids"])
    if expected_nonlocal != observed:
        raise ValueError("Technology recognition lost or duplicated import observations")
    expected_unresolved = Counter(fid for fid, f in doc["facts"]["calls"].items()
                                  if f["status"] == "unresolved")
    matched = Counter(fid for r in doc["integration_candidates"] for fid in r["call_fact_ids"])
    matched.update(doc["unmatched_unresolved_call_fact_ids"])
    if matched != expected_unresolved:
        raise ValueError("Integration classification lost or duplicated unresolved calls")


def validate_intelligence(document, model, graph_bundle=None):
    """Verify a saved model against its original source and graph facts."""
    if document != build_architecture_intelligence(model, graph_bundle):
        raise ValueError("Architecture intelligence differs from authoritative source observations")
    return True


def _node(ident, kind, title, language, subtitle, description, icon, refs, source_ids, status, details, group):
    return {"id": ident, "kind": kind, "title": _display(title, 80), "language": language,
            "module_id": None, "subtitle": _display(subtitle, 100),
            "description": _display(description, 400), "icon_key": icon,
            "source_refs": refs, "source_ids": source_ids, "evidence_status": status,
            "details": details, "technology_badges": [], "group": group}


def _edge(ident, source, target, kind, label, refs, ids, details):
    return {"id": ident, "source": source, "target": target, "kind": kind, "label": label,
            "source_refs": refs, "source_ids": ids, "details": details, "runtime_observed": False}


def build_intelligence_view_plan(document, project_name="CodeMap architecture intelligence", *,
                                 max_nodes=24, max_edges=40):
    """Build bounded Graphviz pages for components, technologies and hypotheses."""
    comps = {c["id"]: c for c in document["components"]}
    techs = {t["id"]: t for t in document["technologies"]}
    component_nodes = {}
    for c in comps.values():
        n_files, n_entries = c["counts"]["modules"], c["counts"]["entry_points"]
        desc = f'{LANGUAGE_NAMES[c["language"]]} · {n_files} {"file" if n_files == 1 else "files"}'
        if n_entries:
            desc += f' · {n_entries} entry {"candidate" if n_entries == 1 else "candidates"}'
        component_nodes[c["id"]] = _node(
            c["id"], "component", c["name"], c["language"], c["role_label"], desc,
            ROLE_ICON[c["role"]], c["source_refs"], c["module_ids"], c["status"],
            {"role": c["role"], "role_evidence": c["role_evidence"], "counts": c["counts"],
             "symbol_ids": c["symbol_ids"], "entry_point_ids": c["entry_point_ids"],
             "technology_ids": c["technology_ids"]}, "Source · " + c["role_label"])
    view_graphs = {gid: {"id": gid, "nodes": {}, "edges": []} for gid in VIEW_IDS}
    def add(gid, n):
        view_graphs[gid]["nodes"][n["id"]] = n
    def link(gid, e):
        view_graphs[gid]["edges"].append(e)

    for n in component_nodes.values():
        add("components", n)
    for r in document["relationships"]:
        labels = []
        if r["call_count"]:
            labels.append(f'Calls ×{r["call_count"]}')
        if r["import_count"]:
            labels.append(f'Imports ×{r["import_count"]}')
        link("components", _edge(r["id"], r["source"], r["target"],
                                  "static_call_candidate" if r["call_count"] else "static_import_candidate",
                                  " · ".join(labels), r["source_refs"],
                                  r["import_fact_ids"] + r["call_fact_ids"], r))

    for u in document["technology_usage"]:
        c, t = comps[u["component_id"]], techs[u["technology_id"]]
        add("technologies", component_nodes[c["id"]])
        add("technologies", _node(t["id"], "technology", t["name"], "/".join(t["languages"]),
                                   CATEGORY_NAMES[t["category"]], "Observed import name, not an installed-package check",
                                   t["icon_key"], t["source_refs"], t["import_fact_ids"], t["status"], t,
                                   "Technology · " + CATEGORY_NAMES[t["category"]]))
        link("technologies", _edge(u["id"], c["id"], t["id"], "static_import_candidate",
                                    f'Import ×{u["observation_count"]}', u["source_refs"], u["import_fact_ids"], u))

    for x in document["integration_candidates"]:
        c, t = comps[x["component_id"]], techs.get(x["technology_id"])
        add("integrations", component_nodes[c["id"]])
        title = x["api"]
        if len(title) > 35:
            # Compact the visual label only; full API identity stays in details.
            title = ".".join(title.rsplit("/", 1)[-1].split(".")[-2:])
        subtitle = x["kind"].replace("_", " ").capitalize().replace("Http", "HTTP").replace("Llm", "LLM").replace("Rpc", "RPC") + " candidate"
        if x["evidence_kind"] == "name_only_candidate":
            subtitle += " · name only"
        add("integrations", _node(x["id"], "integration", title, x["language"], subtitle,
                                   "Lexical API candidate; actual destination unknown",
                                   t["icon_key"] if t else "network", x["source_refs"],
                                   x["call_fact_ids"] + x["import_fact_ids"], x["status"], x,
                                   "API references · " + x["kind"].replace("_", " ").replace("http", "HTTP").replace("llm", "LLM").replace("rpc", "RPC")))
        link("integrations", _edge(_id("R", c["id"], x["id"]), c["id"], x["id"], "integration_call_candidate",
                                    f'Call candidate ×{x["observation_count"]}', x["source_refs"],
                                    x["call_fact_ids"] + x["import_fact_ids"], x))

    for e in document["entry_points"]:
        c = comps[e["component_id"]]
        add("entry_points", component_nodes[c["id"]])
        add("entry_points", _node(e["id"], "entry", e["name"], e["language"], "Entry-point candidate",
                                  e["reason"], "cli" if c["role"] == "interface" else "code",
                                  [e["source"]], [e["symbol_id"] or e["module_id"]], e["status"], e,
                                  "Entry-point naming candidates"))
        link("entry_points", _edge(_id("R", e["id"], c["id"]), e["id"], c["id"], "candidate_membership",
                                     "Candidate in", [e["source"]], [e["symbol_id"] or e["module_id"]], e))

    titles = {"components": "Logical application components", "technologies": "Observed technology imports",
              "integrations": "Integration API candidates", "entry_points": "Entry-point candidates"}
    notes = {"components": "Directory/role hypotheses; edges aggregate resolved static import and call candidates. No deployment boundary is implied.",
             "technologies": "Import spellings only. A library import does not establish installation, usage, or deployed infrastructure.",
             "integrations": "Lexically recognized API call candidates. No actual destination, protocol exchange or cross-language link is established.",
             "entry_points": "Filename and symbol conventions; membership arrows do not show invocation or execution order."}
    views, page_catalog, omitted = [], {}, []
    for gid in VIEW_IDS:
        graph = view_graphs[gid]
        graph["nodes"] = list(graph["nodes"].values())
        pages = paginate_graph(graph, max_nodes=max_nodes, max_edges=max_edges)
        validate_pages(graph, pages, max_nodes=max_nodes, max_edges=max_edges)
        page_catalog[gid] = pages
        if not pages:
            omitted.append({"view": gid, "reason": "No supporting source observations or candidates in the model."})
        nodes = {n["id"]: n for n in graph["nodes"]}
        edges = {e["id"]: e for e in graph["edges"]}
        for i, page in enumerate(pages, 1):
            groups = defaultdict(list)
            vs = []
            for nid in page["node_ids"]:
                n = nodes[nid]
                groups[n["group"]].append(nid)
                vs.append({k: v for k, v in n.items() if k not in {"language", "module_id", "group"}})
            es = [{k: v for k, v in edges[eid].items() if k != "id"} for eid in page["edge_ids"]]
            gs = [{"id": _id("G", page["id"], title), "title": title,
                   "kind": "logical_boundary", "node_ids": members} for title, members in sorted(groups.items())]
            views.append({"id": page["id"], "title": f"{titles[gid]} — {i}/{len(pages)}",
                          "kind": "architecture_intelligence", "purpose": titles[gid], "note": notes[gid],
                          "direction": "LR", "detail_level": "drilldown" if len(pages) > 1 else "overview",
                          "render_policy": "drilldown" if len(pages) > 1 else "overview",
                          "nodes": vs, "edges": es, "groups": gs,
                          "counts": {"nodes": len(vs), "edges": len(es), "groups": len(gs)}})
    plan = {"schema_version": "1.0", "project_name": _display(project_name, 90),
            "evidence_snapshot": {"code_model_fingerprint": document["code_model_fingerprint"],
                                  "unified_graph_fingerprint": document["unified_graph_fingerprint"]},
            "runtime_verified": False, "views": views, "omitted_views": omitted,
            "analysis_notes": {"limitations": document["limitations"],
                               "profile_candidates": document["profile_candidates"]}}
    return plan, page_catalog


def _write_json(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--code-model", required=True, type=Path)
    p.add_argument("--unified-graph", type=Path, help="Optional existing Step 22 graph, validated against input")
    p.add_argument("--output-dir", required=True, type=Path, help="Fresh, non-existing directory")
    p.add_argument("--project-name", default="CodeMap architecture intelligence")
    p.add_argument("--max-nodes", type=int, default=24)
    p.add_argument("--max-edges", type=int, default=40)
    p.add_argument("--render", action="store_true")
    p.add_argument("--render-pages-per-view", type=int, default=3)
    p.add_argument("--page", action="append")
    args = p.parse_args(argv)
    try:
        if not 1 <= args.render_pages_per_view <= 100:
            raise ValueError("Render page limit must be 1–100")
        if args.page and not args.render:
            raise ValueError("--page requires --render")
        model = read_model(args.code_model)
        bundle = json.loads(args.unified_graph.read_text(encoding="utf-8")) if args.unified_graph else None
        doc = build_architecture_intelligence(model, bundle)
        plan, pages = build_intelligence_view_plan(doc, args.project_name,
                                                   max_nodes=args.max_nodes, max_edges=args.max_edges)
        page_ids = [p["id"] for gid in VIEW_IDS for p in pages[gid]]
        chosen = (list(dict.fromkeys(args.page)) if args.page else
                  [p["id"] for gid in VIEW_IDS for p in pages[gid][:args.render_pages_per_view]]) if args.render else []
        if not set(chosen) <= set(page_ids):
            raise ValueError("Requested page does not exist")
        out = args.output_dir
        out.mkdir(parents=True, exist_ok=False)
        _write_json(out / "architecture_intelligence.json", doc)
        _write_json(out / "intelligence_view_plan.json", plan)
        manifest = {"schema_version": SCHEMA_VERSION, "code_model_fingerprint": doc["code_model_fingerprint"],
                    "unified_graph_fingerprint": doc["unified_graph_fingerprint"], "metrics": doc["metrics"],
                    "coverage": doc["coverage"], "runtime_verified": False,
                    "pages": pages, "render_requested": chosen,
                    "not_requested_for_render": [i for i in page_ids if i not in chosen],
                    "render_status": "pending" if chosen else "no_pages" if args.render else "not_requested"}
        path = out / "intelligence_manifest.json"
        _write_json(path, manifest)
        for key, val in doc["metrics"].items():
            print(f"  {key:<34}: {val}")
        print(f"  Parsed source files: {doc['coverage']['parsed_code_files']}/{doc['coverage']['detected_code_files']}")
        if doc["coverage"]["unparsed_supported_files"] or doc["coverage"]["unsupported_code_files"]:
            print("  Partial source coverage; inspect code_model.json file outcomes.")
        print("  LLM calls: 0")
        print(f"  Intelligence → {out / 'architecture_intelligence.json'}")
        if chosen:
            try:
                from .architecture_renderer import render_architecture
                result = render_architecture(plan, out / "rendered", views=chosen, format="both")
                manifest["render_status"] = ("rendered" if all(v["status"] == "rendered" for v in result["views"])
                                             else "partial")
                manifest["render_manifest"] = "rendered/render_manifest.json"
                manifest["render_results"] = result["views"]
            except (OSError, ImportError, RuntimeError, ValueError) as exc:
                manifest["render_status"] = "failed"
                manifest["render_error"] = str(exc)
                print(f"  Rendering failed; intelligence JSON retained: {exc}", file=sys.stderr)
            tmp = path.with_suffix(".tmp")
            _write_json(tmp, manifest)
            tmp.replace(path)
        print(f"  View manifest → {path}")
        return 1 if not model.modules or manifest["render_status"] in {"failed", "partial"} else 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"  Architecture intelligence failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
