import { AgentPreview } from "./agents/AgentPreview";
import { ThemeProvider } from "./core/theme/ThemeProvider";

const App: React.FC = () => {
  // State to store the agent details
  const agentDetails ={
      id: "radimage-summary-pro",
      object: "chatbot",
      created_at: Date.now(),
      name: "RadImage Summary Pro",
      description: "AI assistant specialized in reviewing radiology images and providing structured, conservative, educational summaries.",
      model: "default",
      metadata: {
        logo: "RadImage_Icon.svg",
      },
  };

  return (
    <ThemeProvider>
      <div className="app-container">
        <AgentPreview
          resourceId="radimage-summary-pro"
          agentDetails={agentDetails}
        />
      </div>
    </ThemeProvider>
  );
};

export default App;
