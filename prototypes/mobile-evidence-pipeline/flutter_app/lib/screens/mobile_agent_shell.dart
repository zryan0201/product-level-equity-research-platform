import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../models/mobile_agent_app_state.dart';
import '../models/view_preferences.dart';
import '../services/agent_app_repository.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';
import '../widgets/research_workspace_widgets.dart';
import 'company_workspace_screen.dart';
import 'discover_screen.dart';
import 'product_comparables_screen.dart';

enum SearchFlowStep { search, company, product }

class MobileAgentShell extends StatefulWidget {
  const MobileAgentShell({super.key, required this.repository});

  final AgentAppRepository repository;

  @override
  State<MobileAgentShell> createState() => _MobileAgentShellState();
}

class _MobileAgentShellState extends State<MobileAgentShell> {
  late Future<MobileAgentAppState> _stateFuture;
  SearchFlowStep _currentStep = SearchFlowStep.search;
  String? _selectedProductId;
  ViewPreferences _preferences = const ViewPreferences();
  final List<AgentJobRecord> _queuedJobs = <AgentJobRecord>[];

  @override
  void initState() {
    super.initState();
    _stateFuture = widget.repository.load();
  }

  void _reload() {
    setState(() {
      _stateFuture = widget.repository.load();
    });
  }

  void _updatePreferences(ViewPreferences preferences) {
    setState(() {
      _preferences = preferences;
    });
  }

  Future<void> _queueAgentRun(String query) async {
    if (query.trim().isEmpty) {
      return;
    }
    final queuedJob = await widget.repository.createJob(query);
    if (!mounted) {
      return;
    }
    setState(() {
      if (!widget.repository.isApiBacked) {
        _queuedJobs.insert(0, queuedJob);
      }
      _stateFuture = widget.repository.load();
      _currentStep = SearchFlowStep.company;
      _selectedProductId = null;
    });
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Analyzing ${queuedJob.displayName}.')),
    );
  }

  void _openCompanyResults() {
    setState(() {
      _currentStep = SearchFlowStep.company;
      _selectedProductId = null;
    });
  }

  void _openProduct(String productId) {
    setState(() {
      _currentStep = SearchFlowStep.product;
      _selectedProductId = productId;
    });
  }

  void _backToSearch() {
    setState(() {
      _selectedProductId = null;
      _currentStep = SearchFlowStep.search;
    });
  }

  ResearchNavSection _activeSection() {
    switch (_currentStep) {
      case SearchFlowStep.search:
        return ResearchNavSection.search;
      case SearchFlowStep.company:
        return ResearchNavSection.companyExplorer;
      case SearchFlowStep.product:
        return ResearchNavSection.productComparison;
    }
  }

  void _selectTopProduct(DashboardPayload payload) {
    final rankedProducts = <ProductRecord>[...payload.companySnapshot.products]
      ..sort(
        (ProductRecord a, ProductRecord b) =>
            b.topMatchCount.compareTo(a.topMatchCount),
      );
    final candidate = rankedProducts.firstWhere(
      (ProductRecord product) => product.topMatchCount > 0,
      orElse: () => rankedProducts.first,
    );
    _openProduct(candidate.productId);
  }

  void _handleNavSelect(ResearchNavSection section, MobileAgentAppState state) {
    switch (section) {
      case ResearchNavSection.search:
        _backToSearch();
      case ResearchNavSection.companyExplorer:
        _openCompanyResults();
      case ResearchNavSection.productComparison:
        if (_selectedProductId != null) {
          setState(() {
            _currentStep = SearchFlowStep.product;
          });
        } else {
          _selectTopProduct(state.activePayload);
        }
      case ResearchNavSection.researchWorkspace:
      case ResearchNavSection.watchlist:
      case ResearchNavSection.settings:
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              '${section.label} is queued for the next MVP step. The current prototype focuses on search, company exploration, product comparison, and evidence review.',
            ),
          ),
        );
    }
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<MobileAgentAppState>(
      future: _stateFuture,
      builder: (BuildContext context, AsyncSnapshot<MobileAgentAppState> snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Scaffold(
            body: DashboardBackdrop(
              child: Center(child: CircularProgressIndicator()),
            ),
          );
        }

        if (snapshot.hasError) {
          return Scaffold(
            body: DashboardBackdrop(
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 560),
                  child: DashboardSectionCard(
                    title: 'Could not load the research workspace',
                    subtitle:
                        'The Flutter client is ready, but the app payload was not readable.',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Text(
                          '${snapshot.error}',
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                        const SizedBox(height: 18),
                        FilledButton(
                          onPressed: _reload,
                          child: const Text('Try again'),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          );
        }

        final state = snapshot.requireData;
        final recentJobs = <AgentJobRecord>[
          ..._queuedJobs,
          ...state.recentJobs,
        ];
        final payload = state.activePayload;
        final selectedProduct = _selectedProductId == null
            ? null
            : payload.anchorProductById(_selectedProductId!);

        return LayoutBuilder(
          builder: (BuildContext context, BoxConstraints constraints) {
            final isWide = constraints.maxWidth >= 1180;
            return Scaffold(
              body: DashboardBackdrop(
                child: SafeArea(
                  child: Align(
                    alignment: Alignment.topCenter,
                    child: ConstrainedBox(
                      constraints: BoxConstraints(
                        maxWidth: isWide ? 1600 : 820,
                      ),
                      child: Padding(
                        padding: EdgeInsets.fromLTRB(
                          isWide ? 24 : 14,
                          16,
                          isWide ? 24 : 14,
                          14,
                        ),
                        child: Column(
                          children: <Widget>[
                            ResearchTopNavigation(
                              activeSection: _activeSection(),
                              onSelect: (ResearchNavSection section) =>
                                  _handleNavSelect(section, state),
                            ),
                            const SizedBox(height: 18),
                            _WorkspaceContextBar(
                              state: state,
                              currentStep: _currentStep,
                              onReload: _reload,
                            ),
                            const SizedBox(height: 18),
                            Expanded(
                              child: switch (_currentStep) {
                                SearchFlowStep.search => DiscoverScreen(
                                  state: state,
                                  recentJobs: recentJobs,
                                  queuedJobCount: _queuedJobs.length,
                                  preferences: _preferences,
                                  onQueueAgentRun: _queueAgentRun,
                                  onUpdatePreferences: _updatePreferences,
                                  onOpenFeaturedWorkspace: _openCompanyResults,
                                ),
                                SearchFlowStep.company =>
                                  CompanyWorkspaceScreen(
                                    state: state,
                                    preferences: _preferences,
                                    onUpdatePreferences: _updatePreferences,
                                    onBackToSearch: _backToSearch,
                                    onOpenProduct: _openProduct,
                                  ),
                                SearchFlowStep.product =>
                                  ProductComparablesScreen(
                                    payload: payload,
                                    product:
                                        selectedProduct ??
                                        payload.companySnapshot.products.first,
                                    preferences: _preferences,
                                    onUpdatePreferences: _updatePreferences,
                                    onBackToCompany: _openCompanyResults,
                                  ),
                              },
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            );
          },
        );
      },
    );
  }
}

class _WorkspaceContextBar extends StatelessWidget {
  const _WorkspaceContextBar({
    required this.state,
    required this.currentStep,
    required this.onReload,
  });

  final MobileAgentAppState state;
  final SearchFlowStep currentStep;
  final VoidCallback onReload;

  @override
  Widget build(BuildContext context) {
    final payload = state.activePayload;
    final currentLabel = switch (currentStep) {
      SearchFlowStep.search => 'SEARCH LANDING PAGE',
      SearchFlowStep.company => 'COMPANY RESEARCH DASHBOARD',
      SearchFlowStep.product => 'PRODUCT COMPARISON WORKSPACE',
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
      decoration: BoxDecoration(
        color: AppTheme.parchment.withValues(alpha: 0.92),
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: AppTheme.border),
      ),
      child: Wrap(
        spacing: 12,
        runSpacing: 10,
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: <Widget>[
          Wrap(
            spacing: 10,
            runSpacing: 8,
            children: <Widget>[
              PillTag(label: currentLabel, color: AppTheme.lagoon),
              PillTag(
                label:
                    '${payload.companySnapshot.name} · ${payload.companySnapshot.ticker}',
                color: AppTheme.border,
              ),
              PillTag(
                label: payload.companySnapshot.routingDecision.supportLevel,
                color: AppTheme.amber,
              ),
            ],
          ),
          OutlinedButton.icon(
            onPressed: onReload,
            icon: const Icon(Icons.refresh),
            label: const Text('Reload payload'),
          ),
        ],
      ),
    );
  }
}
