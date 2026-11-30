





<p align="center">   <img src="banner.svg" alt="RED-AGENT" width="100%"/> </p>  # Red-Agent 🤖🔒 > Talk to your proxies. They're listening. Red-Agent is a proxy command center you drive with plain English. "Build me a 3-hop chain through Europe" → it discovers proxies, audits them for DNS leaks and TLS interception, builds the chain, and hands you a proxychains config. No flag-memorizing. ```bas-h git clone https://github.com/Insider77Circle/Red-Agent.git && cd Red-Agent pip install -r requirements.txt cp .env.example .env   # add your DeepSeek API key python main.py ``` Then: `"Find me fast proxies and check for DNS leaks"`  ## 🎯 Why Red-Agent?

Traditional proxy management requires memorizing complex commands and manual configuration. Red-Agent revolutionizes this by:

- **Understanding intent** through natural language
- **Automating tedious tasks** like proxy discovery and testing
- **Providing security assurance** through comprehensive auditing
- **Integrating seamlessly** with existing security tools

## 🎬 Demo

![Demo](assets/demo.gif)

## 🚀 Quick Start

### Installation
```bash
# Clone the repository
git clone https://github.com/Insider77Circle/Red-Agent.git
cd Red-Agent

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Add your DeepSeek API key to .env file

# Run RedAgent
python main.py
```

### Your First Command
```
"Find me fast proxies and check for DNS leaks"
```

## 📊 Architecture Overview

```mermaid
graph TB
    A[User Input] --> B[DeepSeek AI]
    B --> C[Tool Registry]
    C --> D[Proxy Pool Manager]
    C --> E[Security Auditor]
    C --> F[Chain Builder]
    C --> G[Discovery Engine]
    
    D --> H[Proxy Storage]
    E --> I[Security Reports]
    F --> J[Chain Configs]
    G --> K[Public APIs]
    
    H --> L[Proxychains Integration]
    I --> L
    J --> L
    L --> M[External Tools<br/>nmap, curl, etc.]
```

## 🎨 Features

### 🤖 AI-Powered Natural Language Interface
- **Conversational Commands**: "Build me a 3-hop chain through Europe"
- **Context Awareness**: Remembers previous commands and maintains conversation flow
- **Rich Terminal UI**: Beautiful console output with panels, tables, and formatted responses

### 🔄 Complete Proxy Lifecycle Management
```mermaid
flowchart LR
    A[Discovery] --> B[Validation]
    B --> C[Organization]
    C --> D[Maintenance]
    D --> E[Optimization]
    E --> A
    
    style A fill:#f9f,stroke:#333
    style B fill:#bbf,stroke:#333
    style C fill:#bfb,stroke:#333
    style D fill:#fbf,stroke:#333
    style E fill:#ffb,stroke:#333
```

### 🛡️ Advanced Security Auditing
- **DNS Leak Detection**: Ensures your real IP isn't exposed
- **TLS Interception Detection**: Identifies MITM attacks by comparing certificate fingerprints
- **Content Injection Detection**: Finds proxies modifying HTTP responses
- **Anonymity Classification**: Classifies proxies as transparent, anonymous, or elite

### ⛓️ Sophisticated Chain Building
```
┌─────────────────────────────────────────┐
│         Multi-Hop Proxy Chain           │
├─────────────────────────────────────────┤
│  Your IP → Proxy 1 → Proxy 2 → Target  │
│      ↓         ↓         ↓        ↓     │
│   [US]      [DE]      [FR]     [Target] │
└─────────────────────────────────────────┘
```

### 🔌 Proxychains Integration
```bash
# RedAgent generates ready-to-use configurations
proxychains nmap -sS target.com
proxychains curl https://api.example.com
proxychains python scanner.py
```

### 🔍 Tor Support
- **Tor SOCKS5 Integration**: Built-in Tor proxy checking
- **Verification**: Confirms actual Tor routing via Tor Project API
- **Chain Integration**: Use Tor as final hop in proxy chains

## 📁 Project Structure

```
Red-Agent/
├── main.py                 # Entry point with CLI interface
├── mcp_server.py           # MCP server exposing all tools (see MCP.md)
├── requirements.txt        # Python dependencies
├── tests/                  # Pytest suite (python -m pytest tests/)
├── .env.example           # Environment template
├── agent/                 # AI chat session management
│   ├── chat.py           # Chat session handler
│   ├── system_prompt.py  # AI system instructions
│   └── tools.py          # Tool registry system
├── proxy/                 # Proxy management core
│   ├── pool.py           # Proxy storage and management
│   ├── checker.py        # Health and anonymity checking
│   ├── discovery.py      # Proxy discovery from APIs
│   ├── router.py         # Chain building and routing
│   ├── proxychains.py    # Proxychains config generation
│   └── models.py         # Data models and schemas
├── security/              # Security auditing tools
│   ├── dns_leak.py       # DNS leak detection
│   ├── tls_check.py      # TLS interception detection
│   └── analyzer.py       # Comprehensive security analysis
├── observability/         # Monitoring and metrics
│   ├── logger.py         # Structured logging
│   └── metrics.py        # Performance tracking
└── data/                  # Persistent storage
    ├── proxies.json      # Proxy pool database
    └── proxychains.conf  # Generated configurations
```

## 💬 Example Commands

### Proxy Discovery & Management
```
"Find 50 elite proxies from Europe"
"Check all proxies for DNS leaks"
"Remove dead proxies from the pool"
"Show me proxy performance metrics"
```

### Chain Building & Routing
```
"Build a 3-hop chain through US, DE, and FR"
"Create a rotation chain with the fastest proxies"
"Generate proxychains config for nmap scanning"
"Test Tor availability and integrate into chain"
```

### Security Operations
```
"Run comprehensive security audit on all proxies"
"Check for TLS interception on elite proxies"
"Test proxy chain for content injection"
"Verify anonymity levels before sensitive operation"
```

## 🎯 Use Cases

### For Red Teams & Penetration Testers
```mermaid
pie title Red Team Operations
    "Anonymous Reconnaissance" : 35
    "Geographic Testing" : 25
    "Rate Limit Evasion" : 20
    "C2 Communication" : 15
    "Data Exfiltration" : 5
```

### For Blue Teams & Defenders
- **Threat Intelligence**: Safely interact with malicious infrastructure
- **Honeypot Management**: Gather attacker tactics through proxies
- **Control Validation**: Test security controls from external perspectives
- **Incident Response**: Investigate through clean infrastructure

### For Bug Bounty Hunters
- **Scope Compliance**: Test from allowed geographic regions
- **Anonymity Protection**: Maintain privacy while reporting
- **Persistent Testing**: Continue when IPs get blocked
- **Tool Integration**: Use favorite tools through proxy chains

## 🔧 Configuration

### Environment Variables
Create a `.env` file with:
```env
DEEPSEEK_API_KEY=your_api_key_here
```

### Proxy Sources
Red-Agent supports multiple proxy sources:
- **ProxyScrape API**: Free public proxies
- **Geonode API**: Detailed proxy metadata
- **Manual Addition**: Add custom proxies individually or in bulk

### Chain Types
- **strict_chain**: Proxies used in exact order (fail if any proxy fails)
- **dynamic_chain**: Proxies used in order, can skip dead ones
- **random_chain**: Random proxy selection from the chain

## 📈 Performance Metrics

RedAgent does not publish benchmark numbers — and you should be suspicious of
any proxy tool that does. Proxy performance depends entirely on which proxies
are in *your* pool, so a fixed "average" measured on someone else's pool would
tell you nothing about yours. Instead, every metric below is computed live
from your own pool's recorded health-check data by the observability tools:

- **"Show me pool stats"** (`show_pool_stats`) — counts, success rate, and
  latency aggregates for your current pool.
- **"Show me a latency report"** (`show_latency_report`) — fastest/slowest
  ranking of your checked proxies.

### How the metrics are defined

| Metric | Definition |
| --- | --- |
| Success rate | `alive / (alive + dead)`, counting only proxies that have been health-checked at least once. Proxies never checked are excluded, and the value is `null` when no proxy in the pool has been checked yet. |
| Latency (avg / min / max / median) | Aggregates over the `latency_ms` values recorded by health checks for proxies in your pool. |
| Checked / unchecked | How many proxies have a recorded health-check result vs. how many have never been checked. |
| Anonymity breakdown | Counts of your proxies by their most recently detected anonymity level (elite / anonymous / transparent / unknown). |

To populate the data, run a health check first (e.g. "Check all proxies"),
then ask for pool stats or a latency report to see your pool's real numbers.

## ⚠️ Security Considerations

### ✅ What Red-Agent Does Well
- **Active Verification**: Tests proxies before use
- **Transparency**: Shows exactly what tests are run
- **Warning System**: Alerts about potential security issues
- **Clean Infrastructure**: Removes problematic proxies automatically

### ⚠️ Important Limitations
- **Free Proxies**: Public proxies should never be used for sensitive data
- **Trust Model**: You must trust the proxy providers
- **Performance Trade-offs**: Anonymity often comes at the cost of speed
- **Legal Compliance**: Ensure compliance with local laws and regulations

### 🔒 Recommended Practices
1. **Always audit** new proxies before sensitive operations
2. **Use elite anonymity** proxies for critical tasks
3. **Regularly rotate** proxy infrastructure
4. **Monitor for leaks** during long-running operations
5. **Maintain clean infrastructure** with regular health checks

## 🤝 Contributing

We welcome contributions! Please see our [Contributing Guidelines](CONTRIBUTING.md) for details.

### Development Setup
```bash
# Clone and setup development environment
git clone https://github.com/Insider77Circle/Red-Agent.git
cd Red-Agent
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt  # Development dependencies
```

### Running Tests
```bash
pytest tests/ -v
```

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **DeepSeek** for providing the AI API powering natural language interactions
- **ProxyScrape & Geonode** for public proxy APIs
- **The cybersecurity community** for inspiration and feedback

## 📞 Support

- **Issues**: [GitHub Issues](https://github.com/Insider77Circle/Red-Agent/issues)
- **Discussions**: [GitHub Discussions](https://github.com/Insider77Circle/Red-Agent/discussions)
- **Documentation**: [Wiki](https://github.com/Insider77Circle/Red-Agent/wiki)




---

**Made with ❤️ for the cybersecurity community**

*"Talk to your proxies, they're listening."*
---

## 🛡️ REDSTORM RESEARCH suite

Security for the agent layer, not the model layer. More from the lab:

| Repo | What it does |

| [Red-Agent](https://github.com/Insider77Circle/Red-Agent) | AI-powered proxy command center — natural-language red-team operations |
| [AI-PASSWORD-TESTING-AGENT](https://github.com/Insider77Circle/AI-PASSWORD-TESTING-AGENT) | AI-driven password strength testing and vulnerability research |
| [Ghost-Reaper](https://github.com/Insider77Circle/Ghost-Reaper) | AI-powered full-spectrum passive threat detection |
| [MIRAGE](https://github.com/Insider77Circle/MIRAGE) | AI cyber range & honeypot simulator for red-team practice |
| [SCAFFOLD-WATCH](https://github.com/Insider77Circle/SCAFFOLD-WATCH) | Silent guardian for Claude Code — real-time builder monitoring |
| [STEGANO](https://github.com/Insider77Circle/STEGANO) | Invisible-Unicode injection attacks against LLMs + detection PoC |
| [mcp-trust-registry](https://github.com/Insider77Circle/mcp-trust-registry) | Agent-pointable MCP registry with trust verification |

