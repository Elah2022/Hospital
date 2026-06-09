import React from 'react';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import ChatListScreen from '../screens/shared/ChatListScreen';
import ChatThreadScreen from '../screens/shared/ChatThreadScreen';
import ChatInfoScreen from '../screens/shared/ChatInfoScreen';

const Stack = createNativeStackNavigator();

export default function ChatStack() {
  return (
    <Stack.Navigator screenOptions={{ headerShown: false }}>
      <Stack.Screen name="ChatList" component={ChatListScreen} />
      <Stack.Screen name="ChatThread" component={ChatThreadScreen} />
      <Stack.Screen name="ChatInfo" component={ChatInfoScreen} />
    </Stack.Navigator>
  );
}
