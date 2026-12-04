import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:flutter_app/app/dashboard_app.dart';
import 'package:flutter_app/models/mobile_agent_app_state.dart';
import 'package:flutter_app/services/agent_app_repository.dart';

void main() {
  testWidgets('Mobile app renders the discover shell', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final rawJson = File(
      'assets/data/mobile_agent_app_state.json',
    ).readAsStringSync();
    final state = MobileAgentAppState.fromJson(
      jsonDecode(rawJson) as Map<String, dynamic>,
    );

    await tester.pumpWidget(
      FullPipelineApp(repository: _MemoryAgentAppRepository(state)),
    );
    await tester.pumpAndSettle();

    expect(find.text('Discover'), findsWidgets);
    expect(find.text('Mobile agent workspace'), findsOneWidget);
    expect(find.byType(NavigationBar), findsOneWidget);
  });
}

class _MemoryAgentAppRepository extends AgentAppRepository {
  const _MemoryAgentAppRepository(this.state);

  final MobileAgentAppState state;

  @override
  Future<MobileAgentAppState> load() async => state;

  @override
  Future<AgentJobRecord> createJob(String companyQuery) async =>
      AgentJobRecord.queued(companyQuery);
}
