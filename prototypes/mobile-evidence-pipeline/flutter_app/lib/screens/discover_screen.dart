import 'package:flutter/material.dart';

import '../models/mobile_agent_app_state.dart';
import '../models/view_preferences.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';

class DiscoverScreen extends StatefulWidget {
  const DiscoverScreen({
    super.key,
    required this.state,
    required this.recentJobs,
    required this.queuedJobCount,
    required this.preferences,
    required this.onQueueAgentRun,
    required this.onUpdatePreferences,
    required this.onOpenFeaturedWorkspace,
  });

  final MobileAgentAppState state;
  final List<AgentJobRecord> recentJobs;
  final int queuedJobCount;
  final ViewPreferences preferences;
  final ValueChanged<String> onQueueAgentRun;
  final ValueChanged<ViewPreferences> onUpdatePreferences;
  final VoidCallback onOpenFeaturedWorkspace;

  @override
  State<DiscoverScreen> createState() => _DiscoverScreenState();
}

class _DiscoverScreenState extends State<DiscoverScreen> {
  late final TextEditingController _controller;

  static const List<String> _examplePrompts = <String>[
    'Compare CIENA’s WaveLogic 6 with competing optical networking products',
    'Find revenue exposure by product segment',
    'Identify product-level growth drivers',
    'Show competitors with similar product lines',
    'Generate an investment research brief',
  ];

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final featured = widget.state.featuredCompany;
    final trackedCompanies = <AgentJobRecord>[
      widget.state.activeJob,
      ...widget.recentJobs,
    ];

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(8, 8, 8, 28),
      children: <Widget>[
        PageIntro(
          eyebrow: 'PRODUCT-LEVEL EQUITY RESEARCH ASSISTANT',
          title: 'Search like an engine. Read like an analyst.',
          subtitle:
              'Search a public company, product, competitor, or investment question, then move from retrieved evidence into structured product-level research.',
          trailing: widget.queuedJobCount > 0
              ? PillTag(
                  label:
                      '${widget.queuedJobCount} queued agent run${widget.queuedJobCount == 1 ? '' : 's'}',
                  color: AppTheme.amber,
                )
              : const PillTag(
                  label: 'EVIDENCE + CONFIDENCE',
                  color: AppTheme.seafoam,
                ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Search',
          subtitle:
              'The goal is to feel as open-ended as a search engine, but with structured outputs, retained sources, and confidence-aware research steps.',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              _SearchInputBar(
                controller: _controller,
                onAnalyze: () => widget.onQueueAgentRun(_controller.text),
              ),
              const SizedBox(height: 16),
              Text(
                'Example prompts',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 10),
              Wrap(
                spacing: 10,
                runSpacing: 10,
                children: _examplePrompts.map((String prompt) {
                  return ActionChip(
                    label: Text(prompt),
                    onPressed: () {
                      setState(() {
                        _controller.text = prompt;
                      });
                    },
                  );
                }).toList(),
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        LayoutBuilder(
          builder: (BuildContext context, BoxConstraints constraints) {
            final isWide = constraints.maxWidth > 980;
            final cardWidth = isWide
                ? (constraints.maxWidth - 16) / 2
                : constraints.maxWidth;
            return Wrap(
              spacing: 16,
              runSpacing: 16,
              children: <Widget>[
                SizedBox(
                  width: cardWidth,
                  child: DashboardSectionCard(
                    title: 'Current coverage',
                    subtitle:
                        'Open the current workspace or jump back into recent company runs.',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        InkWell(
                          onTap: widget.onOpenFeaturedWorkspace,
                          borderRadius: BorderRadius.circular(20),
                          child: Container(
                            width: double.infinity,
                            padding: const EdgeInsets.all(18),
                            decoration: BoxDecoration(
                              color: AppTheme.paper.withValues(alpha: 0.92),
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(color: AppTheme.border),
                            ),
                            child: Wrap(
                              spacing: 12,
                              runSpacing: 10,
                              alignment: WrapAlignment.spaceBetween,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              children: <Widget>[
                                Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: <Widget>[
                                    Text(
                                      featured.name,
                                      style: Theme.of(
                                        context,
                                      ).textTheme.titleLarge,
                                    ),
                                    const SizedBox(height: 6),
                                    Text(
                                      '${featured.ticker} · ${featured.profileLabel}',
                                      style: Theme.of(
                                        context,
                                      ).textTheme.bodyMedium,
                                    ),
                                  ],
                                ),
                                const PillTag(
                                  label: 'OPEN WORKSPACE',
                                  color: AppTheme.lagoon,
                                ),
                              ],
                            ),
                          ),
                        ),
                        if (trackedCompanies.isNotEmpty) ...<Widget>[
                          const SizedBox(height: 16),
                          Text(
                            'Recent companies',
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                          const SizedBox(height: 10),
                          Wrap(
                            spacing: 10,
                            runSpacing: 10,
                            children: trackedCompanies.take(6).map((
                              AgentJobRecord job,
                            ) {
                              final label = job.ticker.isNotEmpty
                                  ? '${job.displayName} · ${job.ticker}'
                                  : job.displayName;
                              return ActionChip(
                                label: Text(label),
                                onPressed: () {
                                  setState(() {
                                    _controller.text = job.ticker.isNotEmpty
                                        ? job.ticker
                                        : job.displayName;
                                  });
                                },
                              );
                            }).toList(),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
                SizedBox(
                  width: cardWidth,
                  child: DashboardSectionCard(
                    title: 'Research defaults',
                    subtitle:
                        'These defaults follow the user from search into company and product analysis pages.',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Wrap(
                          spacing: 10,
                          runSpacing: 10,
                          children: ConfidencePreset.values.map((
                            ConfidencePreset preset,
                          ) {
                            return ChoiceChip(
                              label: Text(switch (preset) {
                                ConfidencePreset.all => 'All signals',
                                ConfidencePreset.focused => '60%+ confidence',
                                ConfidencePreset.strict => '80%+ confidence',
                              }),
                              selected:
                                  widget.preferences.confidencePreset == preset,
                              onSelected: (_) {
                                widget.onUpdatePreferences(
                                  widget.preferences.copyWith(
                                    confidencePreset: preset,
                                  ),
                                );
                              },
                            );
                          }).toList(),
                        ),
                        const SizedBox(height: 16),
                        Wrap(
                          spacing: 10,
                          runSpacing: 10,
                          children: <Widget>[
                            FilterChip(
                              label: const Text('Include review candidates'),
                              selected:
                                  widget.preferences.includeReviewCandidates,
                              onSelected: (bool selected) {
                                widget.onUpdatePreferences(
                                  widget.preferences.copyWith(
                                    includeReviewCandidates: selected,
                                  ),
                                );
                              },
                            ),
                            FilterChip(
                              label: const Text('Show only matched products'),
                              selected: widget
                                  .preferences
                                  .showOnlyProductsWithMatches,
                              onSelected: (bool selected) {
                                widget.onUpdatePreferences(
                                  widget.preferences.copyWith(
                                    showOnlyProductsWithMatches: selected,
                                  ),
                                );
                              },
                            ),
                          ],
                        ),
                        const SizedBox(height: 18),
                        BulletList(
                          items: <String>[
                            'High confidence means multiple official sources support the conclusion.',
                            'Medium confidence means some inference is still required.',
                            'Low confidence or review-needed items stay visible only if you allow them.',
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            );
          },
        ),
      ],
    );
  }
}

class _SearchInputBar extends StatelessWidget {
  const _SearchInputBar({required this.controller, required this.onAnalyze});

  final TextEditingController controller;
  final VoidCallback onAnalyze;

  @override
  Widget build(BuildContext context) {
    final compact = MediaQuery.sizeOf(context).width < 760;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.parchment.withValues(alpha: 0.96),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: AppTheme.seafoam.withValues(alpha: 0.24)),
        boxShadow: <BoxShadow>[
          BoxShadow(
            color: AppTheme.seafoam.withValues(alpha: 0.10),
            blurRadius: 28,
            offset: const Offset(0, 14),
          ),
        ],
      ),
      child: compact
          ? Column(
              children: <Widget>[
                Row(
                  children: <Widget>[
                    const Padding(
                      padding: EdgeInsets.symmetric(horizontal: 12),
                      child: Icon(
                        Icons.search,
                        size: 28,
                        color: AppTheme.slate,
                      ),
                    ),
                    Expanded(
                      child: TextField(
                        controller: controller,
                        onSubmitted: (_) => onAnalyze(),
                        decoration: const InputDecoration(
                          border: InputBorder.none,
                          hintText:
                              'Search a company, product, competitor, or investment question...',
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(
                    onPressed: onAnalyze,
                    icon: const Icon(Icons.arrow_forward),
                    label: const Text('Analyze'),
                  ),
                ),
              ],
            )
          : Row(
              children: <Widget>[
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 14),
                  child: Icon(Icons.search, size: 30, color: AppTheme.slate),
                ),
                Expanded(
                  child: TextField(
                    controller: controller,
                    onSubmitted: (_) => onAnalyze(),
                    style: Theme.of(context).textTheme.titleLarge,
                    decoration: const InputDecoration(
                      border: InputBorder.none,
                      hintText:
                          'Search a company, product, competitor, or investment question...',
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                FilledButton.icon(
                  onPressed: onAnalyze,
                  icon: const Icon(Icons.arrow_forward),
                  label: const Text('Analyze'),
                ),
              ],
            ),
    );
  }
}
