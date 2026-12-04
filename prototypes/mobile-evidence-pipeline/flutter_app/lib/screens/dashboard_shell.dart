import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../services/payload_repository.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';
import 'comparisons_screen.dart';
import 'overview_screen.dart';
import 'peer_universe_screen.dart';
import 'review_queue_screen.dart';

enum DashboardSection { overview, peers, comparisons, reviewQueue }

class DashboardShell extends StatefulWidget {
  const DashboardShell({super.key, required this.repository});

  final DashboardRepository repository;

  @override
  State<DashboardShell> createState() => _DashboardShellState();
}

class _DashboardShellState extends State<DashboardShell> {
  late Future<DashboardPayload> _payloadFuture;
  DashboardSection _selectedSection = DashboardSection.overview;

  @override
  void initState() {
    super.initState();
    _payloadFuture = widget.repository.load();
  }

  void _reload() {
    setState(() {
      _payloadFuture = widget.repository.load();
    });
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<DashboardPayload>(
      future: _payloadFuture,
      builder: (BuildContext context, AsyncSnapshot<DashboardPayload> snapshot) {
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
                    title: 'Could not load the dashboard payload',
                    subtitle:
                        'The Flutter layer is ready, but the front-end payload was not readable.',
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

        final payload = snapshot.requireData;
        return LayoutBuilder(
          builder: (BuildContext context, BoxConstraints constraints) {
            final isWide = constraints.maxWidth >= 1080;
            final sections = _sectionsFor(payload);
            final selectedIndex = DashboardSection.values.indexOf(
              _selectedSection,
            );

            return Scaffold(
              bottomNavigationBar: isWide
                  ? null
                  : NavigationBar(
                      selectedIndex: selectedIndex,
                      onDestinationSelected: (int index) {
                        setState(() {
                          _selectedSection = DashboardSection.values[index];
                        });
                      },
                      destinations: sections
                          .map(
                            (_SectionDestination section) =>
                                NavigationDestination(
                                  icon: Icon(section.icon),
                                  label: section.label,
                                ),
                          )
                          .toList(),
                    ),
              body: DashboardBackdrop(
                child: SafeArea(
                  child: isWide
                      ? _WideShell(
                          payload: payload,
                          sections: sections,
                          selectedSection: _selectedSection,
                          onSelect: (DashboardSection section) {
                            setState(() {
                              _selectedSection = section;
                            });
                          },
                          onReload: _reload,
                        )
                      : _CompactShell(
                          payload: payload,
                          section: sections[selectedIndex],
                          onReload: _reload,
                        ),
                ),
              ),
            );
          },
        );
      },
    );
  }

  List<_SectionDestination> _sectionsFor(DashboardPayload payload) {
    return <_SectionDestination>[
      _SectionDestination(
        section: DashboardSection.overview,
        label: 'Overview',
        icon: Icons.dashboard_outlined,
        page: OverviewScreen(payload: payload),
      ),
      _SectionDestination(
        section: DashboardSection.peers,
        label: 'Peers',
        icon: Icons.hub_outlined,
        page: PeerUniverseScreen(payload: payload),
      ),
      _SectionDestination(
        section: DashboardSection.comparisons,
        label: 'Comparisons',
        icon: Icons.compare_arrows_outlined,
        page: ComparisonsScreen(payload: payload),
      ),
      _SectionDestination(
        section: DashboardSection.reviewQueue,
        label: 'Review Queue',
        icon: Icons.fact_check_outlined,
        page: ReviewQueueScreen(payload: payload),
      ),
    ];
  }
}

class _WideShell extends StatelessWidget {
  const _WideShell({
    required this.payload,
    required this.sections,
    required this.selectedSection,
    required this.onSelect,
    required this.onReload,
  });

  final DashboardPayload payload;
  final List<_SectionDestination> sections;
  final DashboardSection selectedSection;
  final ValueChanged<DashboardSection> onSelect;
  final VoidCallback onReload;

  @override
  Widget build(BuildContext context) {
    final selected = sections.firstWhere(
      (_SectionDestination destination) =>
          destination.section == selectedSection,
    );

    return Padding(
      padding: const EdgeInsets.all(18),
      child: Row(
        children: <Widget>[
          SizedBox(
            width: 300,
            child: _Sidebar(
              payload: payload,
              sections: sections,
              selectedSection: selectedSection,
              onSelect: onSelect,
            ),
          ),
          const SizedBox(width: 18),
          Expanded(
            child: Column(
              children: <Widget>[
                _TopBar(
                  payload: payload,
                  currentLabel: selected.label,
                  onReload: onReload,
                ),
                const SizedBox(height: 18),
                Expanded(
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(30),
                    child: AnimatedSwitcher(
                      duration: const Duration(milliseconds: 260),
                      child: KeyedSubtree(
                        key: ValueKey<DashboardSection>(selectedSection),
                        child: selected.page,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _CompactShell extends StatelessWidget {
  const _CompactShell({
    required this.payload,
    required this.section,
    required this.onReload,
  });

  final DashboardPayload payload;
  final _SectionDestination section;
  final VoidCallback onReload;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
      child: Column(
        children: <Widget>[
          _TopBar(
            payload: payload,
            currentLabel: section.label,
            onReload: onReload,
          ),
          const SizedBox(height: 16),
          Expanded(child: section.page),
        ],
      ),
    );
  }
}

class _Sidebar extends StatelessWidget {
  const _Sidebar({
    required this.payload,
    required this.sections,
    required this.selectedSection,
    required this.onSelect,
  });

  final DashboardPayload payload;
  final List<_SectionDestination> sections;
  final DashboardSection selectedSection;
  final ValueChanged<DashboardSection> onSelect;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.92),
        borderRadius: BorderRadius.circular(32),
        border: Border.all(color: AppTheme.border),
        boxShadow: <BoxShadow>[
          BoxShadow(
            color: AppTheme.ink.withValues(alpha: 0.05),
            blurRadius: 30,
            offset: const Offset(0, 16),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(
            'Full Pipeline',
            style: theme.textTheme.headlineSmall?.copyWith(color: AppTheme.ink),
          ),
          const SizedBox(height: 6),
          Text(
            '${payload.anchorCompanyName} analyst cockpit',
            style: theme.textTheme.bodyMedium,
          ),
          const SizedBox(height: 22),
          for (final section in sections) ...<Widget>[
            _SidebarButton(
              label: section.label,
              icon: section.icon,
              selected: selectedSection == section.section,
              onTap: () => onSelect(section.section),
            ),
            const SizedBox(height: 10),
          ],
          const Spacer(),
          DashboardSectionCard(
            title: 'Current support level',
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: <Widget>[
                    StatusBadge(
                      label:
                          payload.companySnapshot.routingDecision.supportLevel,
                    ),
                    PillTag(
                      label:
                          payload.companySnapshot.internalProfile.profileLabel,
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Text(
                  payload.companySnapshot.routingDecision.notes.join(' '),
                  style: theme.textTheme.bodyMedium,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _SidebarButton extends StatelessWidget {
  const _SidebarButton({
    required this.label,
    required this.icon,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final IconData icon;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(20),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 180),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
        decoration: BoxDecoration(
          color: selected
              ? AppTheme.seafoam.withValues(alpha: 0.24)
              : Colors.transparent,
          borderRadius: BorderRadius.circular(20),
        ),
        child: Row(
          children: <Widget>[
            Icon(icon, color: selected ? AppTheme.lagoon : AppTheme.slate),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                label,
                style: theme.textTheme.titleMedium?.copyWith(
                  color: selected ? AppTheme.ink : AppTheme.slate,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({
    required this.payload,
    required this.currentLabel,
    required this.onReload,
  });

  final DashboardPayload payload;
  final String currentLabel;
  final VoidCallback onReload;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 16),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.82),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: AppTheme.border),
      ),
      child: Wrap(
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        runSpacing: 12,
        spacing: 16,
        children: <Widget>[
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Text(currentLabel, style: theme.textTheme.headlineSmall),
              const SizedBox(height: 4),
              Text(
                '${payload.companySnapshot.name} (${payload.companySnapshot.ticker}) • payload ${payload.payloadVersion}',
                style: theme.textTheme.bodyMedium,
              ),
            ],
          ),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: <Widget>[
              PillTag(
                label: payload.companySnapshot.routingDecision.profileLabel,
                color: AppTheme.seafoam,
              ),
              PillTag(
                label: 'generated ${_humanizeTimestamp(payload.generatedAt)}',
                color: AppTheme.amber,
              ),
              OutlinedButton.icon(
                onPressed: onReload,
                icon: const Icon(Icons.refresh),
                label: const Text('Reload'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _SectionDestination {
  const _SectionDestination({
    required this.section,
    required this.label,
    required this.icon,
    required this.page,
  });

  final DashboardSection section;
  final String label;
  final IconData icon;
  final Widget page;
}

String _humanizeTimestamp(String value) {
  try {
    final timestamp = DateTime.parse(value).toLocal();
    final month = <String>[
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'May',
      'Jun',
      'Jul',
      'Aug',
      'Sep',
      'Oct',
      'Nov',
      'Dec',
    ][timestamp.month - 1];
    final minute = timestamp.minute.toString().padLeft(2, '0');
    return '$month ${timestamp.day}, ${timestamp.year} ${timestamp.hour}:$minute';
  } catch (_) {
    return value;
  }
}
