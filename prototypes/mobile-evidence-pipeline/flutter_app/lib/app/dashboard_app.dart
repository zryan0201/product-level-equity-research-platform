import 'package:flutter/material.dart';

import '../screens/mobile_agent_shell.dart';
import '../services/agent_app_repository.dart';
import '../theme/app_theme.dart';

class FullPipelineApp extends StatelessWidget {
  FullPipelineApp({super.key, AgentAppRepository? repository})
    : repository = repository ?? createDefaultAgentAppRepository();

  final AgentAppRepository repository;

  static void bootstrap() {
    runApp(FullPipelineApp());
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Product-Level Equity Research Assistant',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      home: MobileAgentShell(repository: repository),
    );
  }
}
